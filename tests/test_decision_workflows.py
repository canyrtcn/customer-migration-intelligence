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

from cmi.ai_settings import (GO_COMPLETIONS, GO_MESSAGES, GO_MODELS, GO_RESPONSES, GO,
                             HIGH_REASONING_REPORT_TOKENS, REPORT_TIMEOUT, REPORT_TOKENS,
                             ModelOutput, visible_output, provider_output)
from cmi.credentials import CredentialStore
from cmi.server import create
from cmi.reporting import snapshot

KEY='fixture-secret-'+'test-value-'*4
MODEL=dict(id='deepseek-v4.1-flash',name='DeepSeek test',type='chat',recommended_api='chat-completions',
           modalities=dict(output=['text']),capabilities=dict(reasoning=dict(effort=['low','high','max'])))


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
        with patch('cmi.server.report_text',return_value=ModelOutput(mock)) as generate:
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

    def test_report_recovers_complete_passages_from_limited_go_reply(self):
        self.assertEqual(self.use_go().status_code,200)
        calls=[]
        def reply(url,**opts):
            if url==GO_MODELS:
                return {'data':[MODEL]}
            if url==GO+'/v1/usage':
                return {'usage':{period:{'status':'ok','percent':2} for period in ('rolling','weekly','monthly')}}
            self.assertEqual(url,GO_COMPLETIONS)
            self.assertEqual(opts['body']['reasoning_effort'],'low')
            self.assertEqual(opts['body']['max_tokens'],REPORT_TOKENS)
            self.assertEqual(opts['timeout'],REPORT_TIMEOUT)
            self.assertRegex(opts['session'],r'^[a-f0-9]{32}$')
            calls.append(url)
            return dict(choices=[dict(finish_reason='length',message=dict(
                reasoning_content='Hidden reasoning is irrelevant.',
                content='[summary]\n77 customers became dormant.\n[actions]\nReview the cooling segment. An unfinished suggestion'))])
        with patch('cmi.ai_settings.request_json',side_effect=reply):
            body=dict(run='demo',date='2011-12-01',language='en',revision=1,consent=True)
            res=self.client.post('/api/report/generate',json=body)
        self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(len(calls),1)
        info=res.json()['narrative']
        self.assertTrue(info['partial'])
        self.assertEqual(info['sections']['summary'],'77 customers became dormant.')
        self.assertEqual(info['sections']['actions'],'Review the cooling segment.')
        self.assertNotIn('Hidden reasoning',res.text)
        self.assertNotIn('unfinished',res.text)
        self.assertIn('limits',info['missing'])

    def test_report_adapts_reasoning_controls_and_budgets_across_go_models(self):
        cases=[
            ('gpt-6-luna','responses',dict(reasoning=dict(supported=True,effort=['none','low','high'])),
             dict(output=128000),GO_RESPONSES,
             lambda b: b['reasoning']=={'effort':'none'} and b['max_output_tokens']==REPORT_TOKENS,
             lambda: dict(status='completed',output=[dict(type='message',role='assistant',
                 content=[dict(type='output_text',text='[summary]\n77 customers became dormant.')])])),
            ('qwen3.8-max','messages',dict(reasoning=dict(supported=True,toggle=True,effort=['low','xhigh'])),
             dict(output=131072),GO_MESSAGES,
             lambda b: b['thinking']=={'type':'disabled'} and b['max_tokens']==REPORT_TOKENS,
             lambda: dict(stop_reason='end_turn',content=[dict(type='text',
                 text='[summary]\n77 customers became dormant.')])),
            ('deepseek-v4-pro','chat-completions',dict(reasoning=dict(supported=True,effort=['high','max'])),
             dict(output=384000),GO_COMPLETIONS,
             lambda b: b['reasoning_effort']=='high' and b['max_tokens']==HIGH_REASONING_REPORT_TOKENS,
             lambda: dict(choices=[dict(finish_reason='stop',message=dict(
                 content='[summary]\n77 customers became dormant.'))])),
            ('kimi-k3','chat-completions',dict(reasoning=dict(supported=True,effort=['max'])),
             dict(output=1048576),GO_COMPLETIONS,
             lambda b: 'reasoning_effort' not in b and b['max_tokens']==HIGH_REASONING_REPORT_TOKENS,
             lambda: dict(choices=[dict(finish_reason='stop',message=dict(
                 content='[summary]\n77 customers became dormant.'))])),
        ]
        for rev,(model_id,api_kind,caps,limit,expected_url,check_body,make_reply) in enumerate(cases,1):
            with self.subTest(model=model_id):
                self.assertEqual(self.use_go(model=model_id).status_code,200)
                seen=[]
                def fake(url,**opts):
                    if url==GO_MODELS:
                        return {'data':[dict(id=model_id,name=model_id,type='chat',recommended_api=api_kind,
                                             modalities=dict(output=['text']),capabilities=caps,limit=limit)]}
                    if url==GO+'/v1/usage':
                        return {'usage':{p:{'status':'ok','percent':1} for p in ('rolling','weekly','monthly')}}
                    self.assertEqual(url,expected_url)
                    self.assertEqual(opts['timeout'],REPORT_TIMEOUT)
                    self.assertTrue(check_body(opts['body']),opts['body'])
                    seen.append(opts['body'])
                    return make_reply()
                with patch('cmi.ai_settings.request_json',side_effect=fake):
                    res=self.client.post('/api/report/generate',json=dict(
                        run='demo',date='2011-12-01',language='en',revision=rev,consent=True))
                self.assertEqual(res.status_code,200,res.text)
                self.assertEqual(len(seen),1)
                self.assertEqual(res.json()['narrative']['sections']['summary'],'77 customers became dormant.')

    def test_range_reports_sum_pairs_and_preserve_endpoint_stocks(self):
        state=self.client.get('/api/state').json()
        endpoint='/api/report/view'
        body=dict(run='demo',date='2011-12-01',language='en',revision=0)
        months=state['data']['months']
        start=months[-4]['t']
        report=self.client.post(endpoint,json=body|dict(mode='range',start=start)).json()
        self.assertEqual(len(report['trend']),4)
        self.assertEqual(report['previous_date'],start)
        pairs=months[-3:]
        kpis=[m['kpi'] for m in pairs]
        self.assertEqual(report['scope']['comparisons'],3)
        self.assertEqual(report['metrics']['entering_d'],sum(k['entering_d'] for k in kpis))
        self.assertEqual(report['metrics']['reactivated'],sum(k['returning'] for k in kpis))
        n=sum(k['denominators'][3] for k in kpis)
        self.assertEqual(report['metrics']['return_denominator'],n)
        self.assertAlmostEqual(report['metrics']['return_rate'],sum(k['returning'] for k in kpis)/n)
        self.assertEqual(report['matrix'][2][3],sum(m['matrix'][2][3] for m in pairs))
        self.assertEqual(report['metrics']['customers'],sum(months[-1]['stock']))
        self.assertEqual(report['segments'][0]['change'],months[-1]['stock'][0]-months[-4]['stock'][0])
        workbook=self.client.post('/api/report/export',json=body|dict(mode='range',start=start)).content
        wb=load_workbook(io.BytesIO(workbook))
        self.assertEqual(wb['Trend'].max_row,5)
        self.assertEqual(len(wb['Trend']._charts),1)
        wb.close()
        total=self.client.post(endpoint,json=body|dict(mode='all')).json()
        self.assertEqual(total['scope']['months'],len(months))
        self.assertEqual(total['scope']['comparisons'],len(months)-1)
        self.assertEqual(total['scope']['start'],months[0]['t'])
        self.assertEqual(self.client.post(endpoint,json=body|dict(mode='range',start='2012-03-01')).status_code,400)

    def test_range_skips_uncovered_months_and_gives_single_month_no_transitions(self):
        data=self.client.get('/api/state').json()['data']
        months=data['months']
        at=months[-1]['t']
        before=months[-4]['t']
        months[-3]['stock']=None
        brief=snapshot(data,'demo',at,'en',mode='range',start=before)
        self.assertEqual(brief['scope']['covered'],3)
        self.assertEqual(brief['scope']['comparisons'],1)
        self.assertIsNone(brief['trend'][1]['counts'])
        self.assertEqual(brief['metrics']['return_denominator'],months[-1]['kpi']['denominators'][3])
        single=snapshot(data,'demo',at,'en',mode='range',start=at)
        self.assertIsNone(single['matrix'])
        self.assertIsNone(single['metrics']['return_rate'])

    def test_stop_reason_is_not_masked_when_no_visible_text_or_content_filtered(self):
        parts=[dict(type='message',role='assistant',content=[dict(type='output_text',text='A complete sentence.')])]
        result=dict(status='incomplete',incomplete_details=dict(reason='max_output_tokens'),output=parts)
        self.assertEqual(visible_output(result,'responses'),ModelOutput('A complete sentence.',True))
        with self.assertRaises(ValueError):
            provider_output(result,'responses')
        with self.assertRaisesRegex(ValueError,'çıktı sınırına'):
            visible_output(result|dict(output=[dict(type='reasoning',summary=[])]),'responses')
        with self.assertRaises(ValueError):
            visible_output(result|dict(incomplete_details=dict(reason='content_filter')),'responses')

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

    def test_brief_prompt_enriches_diagnostics_and_grounding_accepts_turkish_formatting(self):
        from cmi.reporting import brief_prompt, read_brief
        data=self.client.get('/api/state').json()['data']
        ev=snapshot(data,'demo','2011-12-01','tr')
        instructions,task=brief_prompt(ev)
        payload=json.loads(task)
        self.assertEqual(payload['inactivity_forecast_days'],60)
        self.assertEqual(payload['portfolio_balance']['active_combined'],395)
        self.assertEqual(payload['movement_analysis']['cooling_inflow_from_active'],97)
        self.assertEqual(payload['movement_analysis']['cooling_to_dormant'],77)
        self.assertEqual(payload['movement_analysis']['net_direction'],-35)
        self.assertIn('siz dili',instructions)
        # Verify thousands separators, short % rounding, and 60-day window pass grounding while fake numbers drop.
        uci=self.client.get('/api/state').json()['runs']
        self.assertTrue(any(r[0]=='uci' for r in uci))
        raw=('[summary]\nGeri dönüş oranı %49,7 oldu. Aktiften soğumaya 97 müşteri geçti.\n'
             '[findings]\nSahte sayı 88888 elenmelidir. Soğuyanların %52,4 kadarı hareketsizliğe düştü.\n'
             '[limits]\n60 günlük hareketsizlik modeli 5 ayda 2 kez kazandı ve keşifsel kalmalıdır.')
        parsed=read_brief(raw,task)
        self.assertEqual(set(parsed),{'summary','findings','limits'})
        self.assertIn('%49,7',parsed['summary'])
        self.assertIn('97',parsed['summary'])
        self.assertNotIn('88888',parsed['findings'])
        self.assertIn('%52,4',parsed['findings'])
        self.assertIn('60 günlük',parsed['limits'])
        # Also test thousands grouping (e.g., 3.179 matching 3179) and ordinal action prefixes ("Öncelik 2:").
        uci_brief=read_brief('[summary]\nÖnceki ayda 3.179 hareketsiz müşteri vardı.\n'
                             '[actions]\nÖncelik 2: Hareketsiz havuz: 3.179 kişilik kitleye kontrol gruplu test yapın.',
                             '{"d":3179}')
        self.assertIn('3.179',uci_brief['summary'])
        self.assertIn('Hareketsiz havuz: 3.179',uci_brief['actions'])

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
