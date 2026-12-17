"""Credential persistence, report exports, narrative recovery, and guided imports."""

import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from cmi.ai_settings import GO_COMPLETIONS, GO_MODELS, GO
from cmi.credentials import CredentialStore
from cmi.server import create

KEY='fixture-secret-'+'test-value-'*4
MODEL=dict(id='deepseek-v4.1-flash',name='DeepSeek test',type='chat',recommended_api='chat-completions',
           modalities=dict(output=['text']))


class DecisionWorkflows(TestCase):
    def setUp(self):
        self.path=Path(self.enterContext(TemporaryDirectory()))
        self.client=self.session()

    def session(self,ceiling=None):
        env={k:v for k,v in os.environ.items() if k!='CMI_LIVE_REQUESTS'}
        if ceiling is not None:
            env['CMI_LIVE_REQUESTS']=str(ceiling)
        origin='http://127.0.0.1:60101'
        with patch.dict(os.environ,env,clear=True):
            app=create(self.path,origin,'launch')
        client=self.enterContext(TestClient(app,base_url=origin,headers={'Origin':origin,'x-cmi':'1'}))
        self.assertEqual(client.post('/unlock',content='launch').status_code,204)
        return client

    def use_go(self,**kwargs):
        return self.client.post('/api/ai/configure',json=dict(provider='go',key=KEY,model=MODEL['id'])|kwargs)

    @skipUnless(os.name=='nt','Uses Windows user-scoped DPAPI')
    def test_encrypted_profile_survives_restart_and_can_be_forgotten(self):
        result=self.use_go(remember=True)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['ai']['storage'],'dpapi')
        self.assertNotIn(KEY,result.text)
        store=CredentialStore(self.path)
        self.assertNotIn(KEY.encode('utf8'),store.path.read_bytes())
        self.assertEqual(store.load()['profiles']['go']['key'],KEY)
        capped=self.session(0).get('/api/state').json()
        self.assertEqual(capped['ai']['provider'],'rules')
        self.assertEqual(capped['live'],0)
        with patch('cmi.ai_settings.request_json') as network:
            self.client=self.session()
            before=self.client.get('/api/state')
            self.assertEqual(before.json()['ai']['provider'],'go')
            self.assertIn('go',before.json()['ai']['saved_models'])
            self.assertNotIn(KEY,before.text)
            network.assert_not_called()
        erased=self.client.post('/api/ai/forget',json={'provider':'go'}).json()
        self.assertEqual(erased['ai']['provider'],'rules')
        self.assertEqual(store.load()['profiles'],{})
        self.assertEqual(self.session().get('/api/state').json()['ai']['saved_models'],{})

    def test_go_regular_format_and_follow_up_keep_calculated_evidence(self):
        opts=dict(run='demo',date='2011-12-01',context=dict(view='cohort',first='2009-12-01'),
                  language='tr',go=True,api_consent=True,ai_revision=1,conversation='a'*32)
        narrative='## Bulgular\n1. Başlangıçta **45** müşteri vardı.\nTakipte 28 kişi alışveriş yaptı.\n99999 kişi kayboldu.'
        seen=[]
        def inbound(url,**data):
            if url==GO_MODELS:
                return {'data':[MODEL]}
            if url==GO+'/v1/usage':
                return {'usage':{p:{'status':'ok','percent':1} for p in ('rolling','weekly','monthly')}}
            self.assertEqual(url,GO_COMPLETIONS)
            seen.append(data)
            return {'choices':[{'finish_reason':'stop','message':{'content':narrative}}]}
        self.assertEqual(self.use_go().status_code,200)
        with patch('cmi.ai_settings.request_json',side_effect=inbound):
            for question in ('Bu analizi açıkla','Bu oran nasıl hesaplanıyor?'):
                response=self.client.post('/api/ask',json=opts|dict(text=question))
                self.assertEqual(response.status_code,200,response.text)
                body=response.json()
                self.assertIn('45 müşteri',body['comment'])
                self.assertNotIn('99999',body['comment'])
                self.assertIn('28',body['message'])
                self.assertEqual(body['router'],'go')
            self.assertEqual(seen[0]['session'],seen[1]['session'])
            self.assertIn('previous',json.loads(seen[1]['body']['messages'][1]['content']))
            self.assertNotIn(KEY,str(seen[1]['body']))

    def test_report_request_and_styles_share_the_same_snapshot(self):
        self.assertEqual(self.use_go().status_code,200)
        body=dict(run='demo',date='2011-12-01',language='tr',revision=1)
        result=self.client.post('/api/report/view',json=body).json()
        self.assertEqual(result['metrics']['customers'],690)
        self.assertEqual(result['metrics']['entering_d'],77)
        self.assertEqual(result['metrics']['reactivated'],82)
        mock='[summary]\nHareketsizliğe 77 kişi geçti.\n[findings]\n82 kişi yeniden aktifleşti.\n[actions]\nKontrol grubu ayırın.\n[limits]\n999999 kişi kayboldu. Sebep bilinmiyor.'
        with patch('cmi.server.report_text',return_value=mock) as generate:
            self.assertEqual(self.client.post('/api/report/generate',json=body).status_code,400)
            generate.assert_not_called()
            response=self.client.post('/api/report/generate',json=body|dict(consent=True))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['narrative']['sections']['actions'],'Kontrol grubu ayırın.')
            self.assertNotIn('999999',response.text)
            self.assertIn('77',generate.call_args.args[2])
            self.assertEqual(generate.call_count,1)
        result=self.client.post('/api/report/export',json=body)
        self.assertEqual(result.status_code,200,result.text[:100] if result.status_code!=200 else '')
        wb=load_workbook(io.BytesIO(result.content))
        self.assertEqual(wb['Rapor']['B5'].value,690)
        self.assertEqual(wb['Rapor']['B8'].number_format,'0.00%')
        self.assertEqual(wb['Aksiyonlar'].freeze_panes,'B2')
        self.assertEqual(len(wb['Segmentler']._charts),1)
        self.assertEqual(wb['AI yorumu']['B4'].value,'Kontrol grubu ayırın.')
        self.assertTrue(all(c.data_type!='f' for sheet in wb for row in sheet for c in row))
        wb.close()
        older=self.client.post('/api/report/view',json=body|dict(date='2011-06-01')).json()
        self.assertIsNone(older['narrative'])
        self.assertTrue(all(not task['ready'] for task in older['evaluation']))

    def test_turkish_csv_mapping_and_missing_optional_fields(self):
        first='Müşteri No;Fatura;İşlem Tarihi;Net Tutar;Ignore\n'
        data=(first+'u1;i1;12.01.2024;1.234,50;not imported\nu2;i2;14.05.2024;200,75;\n').encode()
        inspect=self.client.post('/api/import/columns?source=csv',content=data).json()
        self.assertEqual(inspect['delimiter'],';')
        self.assertEqual(inspect['columns'],dict(customer=0,invoice=1,at=2,amount=3))
        mapping=dict(columns=inspect['columns'],digest=inspect['digest'],currency='TRY',decimals='comma')
        headers={'x-cmi-mapping':json.dumps(mapping)}
        url='/api/stage?source=csv&start=2024-01-01&end=2024-07-01&delimiter=%3B&dmy=true'
        changed=self.client.post(url,headers=headers,content=data.replace(b'Ignore',b'Other'))
        self.assertEqual(changed.status_code,400)
        staged=self.client.post(url,headers=headers,content=data)
        self.assertEqual(staged.status_code,200,staged.text)
        self.assertEqual(staged.json()['plan']['quality']['net_minor'],143525)
        self.assertEqual(staged.json()['plan']['quality']['invoices'],2)
        self.assertEqual(self.client.get('/api/state').json()['run'],'demo')
        self.assertNotIn('not imported',staged.text)

    def test_excel_sheet_selection_preserves_formula_boundary(self):
        w=Workbook()
        w.active.title='Cover sheet'
        w.active.append(['Guide'])
        s=w.create_sheet('Orders')
        s.append(['Date','Customer','Invoice','Amount'])
        s.append(['2024-02-01','u1','i1','=8*7'])
        buffer=io.BytesIO()
        w.save(buffer)
        w.close()
        data=buffer.getvalue()
        inspected=self.client.post('/api/import/columns?source=xlsx&sheet=1',content=data)
        self.assertEqual(inspected.status_code,200)
        info=inspected.json()
        self.assertEqual(info['sheets'],['Cover sheet','Orders'])
        headers={'x-cmi-mapping':json.dumps(dict(sheet=1,digest=info['digest'],columns=info['columns'],currency='TRY'))}
        response=self.client.post('/api/stage?source=xlsx&start=2024-01-01&end=2024-07-01',headers=headers,content=data)
        self.assertEqual(response.status_code,400)
        self.assertNotIn('8*7',response.text)
