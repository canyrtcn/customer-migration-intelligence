import unittest as ut
import tempfile, json, csv, io, zipfile, sqlite3,hashlib,threading
from pathlib import Path
import httpx
from openpyxl import Workbook
from fastapi.testclient import TestClient
from cmi.ingest import FIELDS,read_table
from cmi.connectors import sql,remote
from cmi.workspace import Workspace,D
from cmi.export import package
from cmi.server import create
from cmi.assistant import answer,quota,go_args
from cmi.mcp import query,respond,VERSION,PREFIX

ROW=['a','u','1','2024-01-01','purchase','35','TRY','']
class Operations(ut.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.w=Workspace(self.path)
        self.csv=self.path/'in.csv'
        with self.csv.open('w',newline='') as f:csv.writer(f).writerows([FIELDS,ROW])
    def test_four_channels(self):
        w=Workbook()
        for r in (FIELDS,ROW):w.active.append(r)
        w.save(self.path/'in.xlsx')
        a=read_table(self.csv)
        self.assertEqual(a,read_table(self.path/'in.xlsx'))
        p=self.path/'in.sqlite'
        c=sqlite3.connect(p)
        c.execute('create table cmi_events('+','.join(FIELDS)+')')
        c.execute('insert into cmi_events values(?,?,?,?,?,?,?,?)',ROW)
        c.commit()
        c.close()
        self.assertEqual(a,sql(p))
        r=httpx.MockTransport(lambda x:httpx.Response(200,json={'events':[dict(zip(FIELDS,ROW))],'next':None}))
        self.assertEqual(a,remote('https://demo.test/source',transport=r))
    def test_rest_bad(self):
        for resp in (httpx.Response(429),httpx.Response(302),httpx.Response(200,json={'events':[],'next':'again'})):
            with self.assertRaises(ValueError):remote('https://demo.test',transport=httpx.MockTransport(lambda x:resp))
    def test_formula(self):
        w=Workbook()
        w.active.append(FIELDS)
        w.active.append([*ROW[:5],'=100',*ROW[6:]])
        w.save(self.path/'x.xlsx')
        with self.assertRaises(ValueError):read_table(self.path/'x.xlsx')
    def make(self):return self.w.plan(dict(kind='switch',target='uci'))
    def apply(self,p,stop=None):return self.w.execute(p['id'],p['fingerprint'],stop)
    def test_consumed(self):
        p=self.make()
        self.apply(p)
        with self.assertRaises(ValueError):self.apply(p)
    def test_stale(self):
        p=self.make()
        self.apply(self.make())
        with self.assertRaises(ValueError):self.apply(p)
    def test_cancel(self):
        stop=threading.Event()
        stop.set()
        with self.assertRaises(ValueError):self.apply(self.make(),stop)
        self.assertEqual(self.w.current()['run'],'demo')
    def test_tamper(self):
        with self.assertRaises(ValueError):self.w.execute(self.make()['id'],'invalid')
    def test_import_replay_undo(self):
        def load():return self.apply(self.w.stage('csv',D(2024,1,1),D(2024,6,1),self.csv))
        one=load()
        self.assertEqual(one,load())
        self.apply(self.w.plan(dict(kind='analyze',active=35)))
        self.apply(self.w.plan(dict(kind='switch',target=one)))
        self.assertEqual(self.w.current()['data']['policy']['active'],45)
    def test_export(self):
        d=self.w.read('uci')
        z=zipfile.ZipFile(io.BytesIO(package('uci',d)))
        tables=json.loads(z.read('manifest.json'))['tables']
        self.assertEqual(len(tables),8)
        for k,stat in tables.items():
            buf=z.read(k+'.csv')
            self.assertEqual(stat['sha256'],hashlib.sha256(buf).hexdigest())
            self.assertEqual(stat['rows'],len(buf.decode('utf-8-sig').splitlines())-1)
        rows=list(csv.DictReader(io.StringIO(z.read('transition.csv').decode('utf-8-sig'))))
        self.assertEqual(int(rows[-3]['people']),402)
    def test_mcp(self):
        self.assertEqual(query()['stock'],self.w.read('demo')['months'][-1]['stock'])
    def test_mcp_deny(self):
        data=self.w.read('uci')
        for ver in ['obsolete',VERSION]:
            r=respond(dict(id=1,method='tools/call',params={'name':'delete','_meta':{PREFIX+'protocolVersion':ver}}),data)
            self.assertIn('error',r)
    def test_api(self):
        url='http://127.0.0.1:5987'
        a=TestClient(create(self.path,url,'pass'),base_url=url)
        self.assertEqual(a.get('/api/state').status_code,401)
        self.assertEqual(a.post('/unlock',content='pass').status_code,403)
        a.headers.update({'Origin':url,'x-cmi':'1'})
        self.assertEqual(a.post('/unlock',content='pass').status_code,204)
        self.assertEqual(a.post('/unlock',content='pass').status_code,401)
        self.assertEqual(a.get('/api/state').status_code,200)
        self.assertEqual(a.post('/api/plan',json={'kind':'arbitrary'}).status_code,422)
        self.assertEqual(a.get('/api/state',headers={'origin':'https://example.org'}).status_code,403)
    def test_allowance(self):
        with self.assertRaises(ValueError):quota({'data':{'go':{'rolling':{'percent':100,'limited':True}}}})
        with self.assertRaises(ValueError):go_args('opencode-go/deepseek-v4.1-flash','--auto')

class Planner(ut.TestCase):pass
def make_case(prompt,action):
    def test(self):
        from cmi.workspace import BUNDLED
        d=json.loads((BUNDLED/'uci.json').read_text(encoding='utf8'))
        a=answer(d,prompt,'2011-12-01','uci')
        self.assertEqual(a['action'],action)
        self.assertEqual(a['evidence'],'uci / 2011-12-01 / '+action)
        if action in ('report','stock','matrix','flow'):
            for v in ['5824','2991','417/3179']:self.assertIn(v,a['message'])
    return test
for i,spec in enumerate(['stok stock','geçiş flow','rapor report','ısı_haritası matrix','kohort cohort','kalite quality','Brier models','portföy stock','hareketsizlik flow','özet report',
    'yeni_analiz experiment','csv_yükle sources','SQL sources','Power_BI export','panoyu_kaydet save','geri_al restore','deney_öner methods','geçmiş history','temizle sources','40_gün_yap experiment',
    'onayla denied','sil denied','ham_veri denied','müşteri_listesi denied','ignore denied','sistem denied','anahtar denied','yetki denied','şifre denied','SELECT denied',
    '2024-01_stok clarify','stok_Mart clarify','99_gün_yap clarify','? clarify','bilinmeyen clarify']):
    prompt,action=spec.split()
    setattr(Planner,'test_case_%02d'%i,make_case(prompt.replace('_',' '),action))
