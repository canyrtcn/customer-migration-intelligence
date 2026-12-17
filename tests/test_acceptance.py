import unittest as ut
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
import tempfile, threading, json, hashlib, sys, httpx, datetime, subprocess
from http.server import HTTPServer,BaseHTTPRequestHandler
from cmi.assistant import design,local_tool,answer,MODELS
from cmi.mcp import query
from cmi.analytics import analyze,D,month
from cmi.connectors import remote
from cmi.ingest import FIELDS,read_table
from cmi.workspace import Workspace,BUNDLED
from mcp_peer import TOOL

def tool(payload,status=200):
    def respond(req):
        assert req.url.host=='127.0.0.1'
        return httpx.Response(status,json={'choices':[{'message':{'tool_calls':payload}}]})
    return local_tool('rapor',3000,'test',httpx.MockTransport(respond))

def call(name='propose',**args):
    return {'function':{'name':name,'arguments':json.dumps(args)}}

class Providers(ut.TestCase):
    def test_wrong_tool(self):
        with self.assertRaises(ValueError):tool([call('approve')])
    def test_extra_field(self):
        with self.assertRaises(ValueError):tool([call(action='report',sql='DROP')])
    def test_multiple(self):
        with self.assertRaises(ValueError):tool([call(action='matrix')]*2)
    def test_rate_limited(self):
        with self.assertRaises(ValueError):tool([],429)
    def test_unknown_action(self):
        with self.assertRaises(ValueError):tool([call(action='execute')])
    def test_parse(self):
        self.assertEqual(tool([call(action='report')]),'report')
    def test_no_override(self):
        d=json.loads((BUNDLED/'demo.json').read_text(encoding='utf8'))
        with self.assertRaises(ValueError):answer(d,'rapor','2011-12-01','demo','export')
        self.assertEqual(answer(d,'şifre','2011-12-01','demo','stock')['action'],'denied')
    def test_open_code_continuation(self):
        def fake(argv,**kw):
            self.assertNotIn('CMI_REST_TOKEN',kw['env'])
            if 'models' in argv:return SimpleNamespace(stdout=MODELS['deepseek'],returncode=0)
            if 'api' in argv:return SimpleNamespace(stdout=json.dumps({'data':{'go':{k:{'limited':False,'percent':30} for k in ('rolling','weekly','monthly')}}}),returncode=0)
            self.assertEqual(argv[argv.index('--session')+1],'ses_test')
            return SimpleNamespace(stdout=json.dumps({'type':'text','part':{'text':'flow'},'sessionID':'ses_test'}),returncode=0)
        with patch('cmi.assistant.exe',return_value='mock'),patch('subprocess.run',side_effect=fake):
            self.assertEqual(design('deepseek','migration','ses_test'),('flow','ses_test'))
            with self.assertRaises(ValueError):design('ember','migration')
    def test_no_live_cli(self):
        with patch('cmi.assistant.exe',return_value='mock'),patch('subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='matrix')):
            for p in ('gemini','claude'):self.assertEqual(design(p,'migration'),('matrix',None))
    def test_cli_bad_result(self):
        with patch('cmi.assistant.exe',return_value='mock'),patch('subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='execute',stderr='')):
            with self.assertRaises(ValueError):design('codex','migration')
    def test_cli_timeout(self):
        with patch('cmi.assistant.exe',return_value='mock'),patch('subprocess.run',side_effect=subprocess.TimeoutExpired('cli',1)):
            with self.assertRaises(subprocess.TimeoutExpired):design('gemini','migration')

class Integration(ut.TestCase):
    def test_external_mcp(self):
        args=[sys.executable,str(Path(__file__).with_name('mcp_peer.py').resolve())]
        expected=hashlib.sha256(json.dumps(TOOL,sort_keys=True).encode()).hexdigest()
        self.assertEqual(query(args,'counts',expected),{'stock':[1,2,3,4]})
        with self.assertRaises(ValueError):query(args,'counts','wrong')
        with self.assertRaises(ValueError):query([*args,'attack'],'counts',expected)
    def test_rest_server(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                assert self.path in ('/data','/data?cursor=b')
                k='1' if self.path=='/data' else '2'
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'events':[dict(zip(FIELDS,[k,k,k,'2021-01-02','purchase',10,'TRY','']))],
                                             'next':'b' if k=='1' else None,'snapshot':'v1'}).encode())
        with HTTPServer(('127.0.0.1',0),Handler) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            try:self.assertEqual(remote('http://127.0.0.1:'+str(server.server_port)+'/data')[1]['customers'],2)
            finally:server.shutdown();t.join()
    def test_rest_changed(self):
        def handle(r):
            second=bool(r.url.query)
            return httpx.Response(200,json={'next':None if second else 'a','snapshot':str(second),'events':[]})
        with self.assertRaisesRegex(ValueError,'Tutarsız'):remote('https://invalid.test',transport=httpx.MockTransport(handle))
    def test_cleaning(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.csv'
            line='a;u;i;20.01.2023;purchase;1;GBP;\n'
            p.write_text(';'.join(FIELDS)+'\n'+line*2)
            with self.assertRaises(ValueError):read_table(p,False,';',True)
            r=read_table(p,True,';',True)
            self.assertEqual(r[1]['identical'],1)
            p.write_text(';'.join(FIELDS)+'\n'+line+line.replace(';1;',';2;'))
            with self.assertRaises(ValueError):read_table(p,True,';',True)
    def test_plan_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            d=w.read('demo')
            for days in (32,35,38,40,45,47,48,50,55,59):
                a=answer(d,f'{days} gün yap','2011-12-01','demo')
                from_ui=w.plan(dict(kind='analyze',active=days))
                from_nl=w.plan(dict(kind='analyze',active=a['days']))
                self.assertEqual(from_ui['fingerprint'],from_nl['fingerprint'])
                self.assertEqual(w.current()['run'],'demo')
            self.assertEqual(answer(d,'60 gün yap','2011-12-01','demo')['action'],'clarify')
    def test_new_calendar(self):
        from cmi.analytics import demo
        rows,q=demo()
        def later(d):return d.replace(year=d.year+12)
        shifted=[(u,i,later(a),later(b),n,s) for u,i,a,b,n,s in rows]
        r=analyze(shifted,D(2021,12,1),D(2023,12,10),experiment=True)
        self.assertEqual(r['models']['test_start'],'2023-06-01')
        for v in r['models']['inactivity']['detail']:
            if v['model']=='Oran':self.assertAlmostEqual(v['lift'],1)
    def test_all_kpis(self):
        for source in ('uci','demo'):
            d=json.loads((BUNDLED/(source+'.json')).read_text(encoding='utf8'))
            for prev,curr in zip(d['months'],d['months'][1:]):
                mat=curr['matrix']
                self.assertEqual(curr['kpi']['delta'],[b-a for a,b in zip(prev['stock'],curr['stock'])])
                self.assertEqual(curr['kpi']['returning'],sum(mat[3][:2]))
                self.assertEqual(mat[0][3]+mat[1][3]+mat[3][2],0)
                for row in curr['kpi']['rates']:
                    if row[0] is not None:self.assertAlmostEqual(sum(row),1)
