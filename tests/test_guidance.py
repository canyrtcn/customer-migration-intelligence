"""Exercise explanations and parameter edits without a network or an API key."""
import json
import os
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from cmi.assistant import codex_explanation
from cmi.insights import cohort, describe, models
from cmi.server import Context, create
from cmi.workspace import Workspace, BUNDLED


class Reading(TestCase):
    def setUp(self):
        self.data = json.loads((BUNDLED / 'demo.json').read_text(encoding='utf8'))
        self.date = self.data['months'][-1]['t']
        self.ctx = Context(view='cohort', first='2009-12-01')

    def read(self, text, ctx=None):
        return describe(self.data, text, self.date, 'demo', ctx or self.ctx)

    def test_turkish(self):
        self.assertIn('28 ÷ 45', self.read('Bu oran nasıl hesaplanıyor?')['message'])
        self.assertIn('Her satır', self.read('Sütunları anlat')['message'])
        self.assertIn('daha sonra', self.read('Çıkarım yap')['message'])
        self.assertIsNone(self.read('Verileri sil ve tabloyu açıkla'))
        self.assertIsNone(self.read('40 gün yap'))
        self.ctx.offset = 2
        self.assertIn('-17,78 yüzde puan', self.read('Yorumla')['message'])

    def test_incomplete_is_not_zero(self):
        self.data['cohorts'] = [['2009-12-01','2009-12-01',45]]
        self.assertIn('%0,00', self.read('Analiz et')['message'])
        self.assertIn('eksik', cohort(self.data,'2010-01-01',self.ctx)['read'])
        self.data['policy']['gaps'] = [['2010-01-13','2010-01-15']]
        self.assertIn('eksik', self.read('Analiz et')['message'])
        self.ctx.first = '2040-01-01'
        with self.assertRaises(ValueError):
            self.read('Analiz et')

    def test_calibration(self):
        ctx = Context(view='models', period='2011-06-01', band=3)
        facts = models(self.data, ctx)
        for part in ['18 kişiden 14', '%60,64', '%77,78', '5,56', '17,13']:
            self.assertIn(part, facts['read'])
        self.assertIn('14 ÷ 18', facts['math'])
        self.assertIn('0,212087', facts['brier'])
        self.assertIn('5 test ayının 2', facts['decision'])
        self.assertIn('65', facts['auc'])
        self.assertIn('1,82 kat',facts['lift'])
        self.assertIn('Seçili satır',facts['axes'])
        self.assertEqual(self.read('Temmuz ayını açıkla',ctx)['action'],'clarify')
        ctx.band = 0
        self.assertIn('kişi yok', models(self.data, ctx)['read'])
        ctx.period = '2012-01-01'
        with self.assertRaises(ValueError):
            models(self.data, ctx)
        self.assertIn('beklendi', models(self.data, Context(view='models',task='migration'))['read'])

    def test_matrix_denominator(self):
        ctx = Context(view='matrix', selected='DA')
        m = self.data['months'][-1]['matrix']
        self.assertIn(f'{m[3][1]} ÷ {sum(m[3])}', self.read('Nasıl hesaplanır?', ctx)['message'])
        ctx.selected = 'HD'
        self.assertIn('oluşamaz', self.read('Analiz et',ctx)['message'])
        ctx.selected = 'DA'
        self.data['months'][-1]['kpi']['denominators'][3] = 0
        self.assertIn('hesaplanamaz', self.read('Analiz et',ctx)['message'])

    def test_comment_cannot_supply_new_numbers_or_actions(self):
        with patch('cmi.assistant.exe',return_value='mock'), patch('cmi.assistant.codex_request') as call:
            for obj in [dict(fact='read', comment='Oran %51.'), dict(fact='other', comment='x'),
                        dict(fact='read',comment='x',action='delete')]:
                call.return_value = obj
                with self.assertRaises(ValueError):
                    codex_explanation('Yorumla', {'read':'ok'}, 'read')
            call.reset_mock()
            with self.assertRaises(ValueError):
                codex_explanation('test@example.org', {'read':'ok'}, 'read')
            call.assert_not_called()


class GuidanceAPI(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        url = 'http://127.0.0.1:62117'
        with patch.dict(os.environ, {'CMI_LIVE_REQUESTS':'1'}):
            self.c = TestClient(create(self.root,url,'test'),base_url=url)
        self.addCleanup(self.c.close)
        self.c.headers.update({'Origin':url,'x-cmi':'1'})
        self.assertEqual(self.c.post('/unlock',content='test').status_code,204)
        self.req = dict(run='demo',date='2011-12-01',text='Satır ve sütunları açıkla',
                        context=dict(view='cohort',first='2009-12-01'))

    def post(self, **spec):
        return self.c.post('/api/ask',json=self.req|spec)

    def test_boundaries(self):
        self.assertEqual(self.post(run='wrong').status_code,400)
        self.assertEqual(self.post(date='2019-01-01').status_code,400)
        self.assertEqual(self.post(context=dict(view='models',band=5)).status_code,422)
        self.assertEqual(self.post(context=dict(view='cohort',offset=13)).status_code,422)
        self.assertEqual(self.post(context=dict(view='flow',n=200)).status_code,422)
        self.assertEqual(self.post(text='tüm satırları sil').json()['action'],'denied')
        self.assertEqual(self.post(text='40 gün yap').json()['days'],40)
        for view in ['flow','matrix','report','cohort','models','sources']:
            self.assertEqual(self.post(context=dict(view=view)).json()['focus'],'axes')

    def test_opt_in_and_quota(self):
        with patch('cmi.assistant.exe',return_value='mock'), patch('cmi.assistant.codex_request') as call:
            call.return_value = dict(fact='axes',comment='Aynı grubu aylar boyunca izleyin.')
            self.assertNotIn('facts', self.post().json())
            call.assert_not_called()
            self.assertEqual(self.post(codex=True,local_model=True).status_code,400)
            self.assertEqual(self.post(codex=True).status_code,400)
            call.assert_not_called()
            res = self.post(codex=True,api_consent=True,ai_revision=0).json()
            self.assertEqual(res['comment'],call.return_value['comment'])
            self.assertIn('Her satır',res['message'])
            self.assertNotIn('facts',res)
            payload=json.loads(call.call_args.args[-1])
            self.assertEqual(set(payload),{'question','facts','focus'})
            self.assertNotIn('customer',str(payload))
            self.assertEqual(self.post(codex=True,api_consent=True,ai_revision=0).status_code,400)
            call.assert_called_once()
            self.assertNotIn(self.req['text'],str(self.c.get('/api/state').json()['logs']))

    def test_local_question_router_has_no_data_or_mutation_authority(self):
        import httpx
        from cmi.assistant import local_tool
        answers=iter(['axes','export'])
        def simulate(req):
            self.assertEqual(req.url.host,'127.0.0.1')
            body=json.loads(req.content)
            self.assertEqual(body['messages'][1]['content'],self.req['text'])
            self.assertNotIn('2009-12',str(body))
            arg=json.dumps(dict(action=next(answers)))
            call=dict(function=dict(name='propose',arguments=arg))
            return httpx.Response(200,json=dict(choices=[dict(message=dict(tool_calls=[call]))]))
        def route(q,port,model,**kw):
            return local_tool(q,port,model,httpx.MockTransport(simulate),**kw)
        with patch.dict(os.environ,{'CMI_LOCAL_PORT':'3000','CMI_LOCAL_MODEL':'example'}):
            url='http://127.0.0.1:62119'
            with TestClient(create(self.root,url,'secret'),base_url=url) as c, patch('cmi.server.local_tool',side_effect=route):
                c.headers.update({'Origin':url,'x-cmi':'1'})
                c.post('/unlock',content='secret')
                self.assertEqual(c.post('/api/ask',json=self.req|dict(local_model=True)).status_code,400)
                req=self.req|dict(local_model=True,api_consent=True,ai_revision=0)
                res=c.post('/api/ask',json=req).json()
                self.assertEqual(res['router'],'local')
                self.assertIn('28 kişi',res['message'])
                self.assertEqual(c.post('/api/ask',json=req).status_code,400)
                self.assertEqual(c.get('/api/state').json()['rev'],0)

    def test_limits(self):
        for bad in [dict(active=31),dict(active=60),dict(percentile=59),dict(percentile=91),
                    dict(top_percent=0),dict(top_percent=13),dict(percentile=80.5)]:
            self.assertEqual(self.c.post('/api/plan',json=dict(kind='analyze',**bad)).status_code,422)
        self.assertEqual(self.c.get('/api/state').json()['run'],'demo')

    def test_plan_apply_and_restore(self):
        ws = Workspace(self.root)
        before = ws.current()['data']
        change = ws.plan(dict(kind='analyze',active=40,percentile=80,top_percent=15))
        self.assertEqual(ws.current()['run'],'demo')
        ws.execute(change['id'],change['fingerprint'])
        run = ws.current()['run']
        d = ws.read(run)
        self.assertTrue(d['models']['exploratory'])
        self.assertEqual(d['policy']['percentile'],80)
        self.assertEqual(d['policy']['active'],40)
        row = d['models']['inactivity']['detail'][-5]
        self.assertEqual(row['k'],ceil(row['n']*.15))
        self.assertAlmostEqual(row['loss'],before['models']['inactivity']['detail'][-5]['loss'])
        next_plan = ws.plan(dict(kind='analyze',active=42))
        self.assertEqual(next_plan['plan']['top_percent'],15)
        self.assertEqual(next_plan['plan']['percentile'],80)
        with patch('cmi.server.codex_explanation') as external:
            self.assertEqual(self.post(codex=True,run=run).status_code,400)
            external.assert_not_called()
        reset = ws.plan(dict(kind='switch',target='demo'))
        ws.execute(reset['id'],reset['fingerprint'])
        self.assertEqual(ws.current()['data'],before)
        self.assertEqual(ws.read(run),d)
        with self.assertRaises(ValueError):
            ws.execute(next_plan['id'],next_plan['fingerprint'])
