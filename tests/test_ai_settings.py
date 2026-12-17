"""All HTTP and model clients are simulated. No user credentials are read."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from cmi.ai_settings import API, request_json
from cmi.server import create


class Connections(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.url='http://127.0.0.1:62211'
        self.key='sk-'+'fakeTestOnly'*4
        self.spec=dict(provider='openai',model='example-model',key=self.key,limit=1)
        self.req=dict(context=dict(view='cohort',first='2009-12-01'),run='demo',
                      text='Bu oran nasıl hesaplanıyor?',date='2011-12-01')
        self.client=self.start()

    def start(self,cap=None):
        env={k:v for k,v in os.environ.items() if not k.startswith('CMI_')}
        if cap is not None:env['CMI_LIVE_REQUESTS']=str(cap)
        with patch.dict(os.environ,env,clear=True):
            c=TestClient(create(self.home,self.url,'secret'),base_url=self.url)
        self.addCleanup(c.close)
        c.headers.update({'Origin':self.url,'x-cmi':'1'})
        self.assertEqual(c.post('/unlock',content='secret').status_code,204)
        return c

    def post(self,body,operation='configure'):
        response=self.client.post('/api/ai/'+operation,json=body)
        self.assertNotIn(self.key,response.text)
        return response

    def ask(self,**kw):
        return self.client.post('/api/ask',json=self.req|kw)

    def state(self):
        data=self.client.get('/api/state')
        self.assertNotIn(self.key,data.text)
        return data.json()

    def test_default_offline_and_greeting(self):
        self.assertEqual(self.state()['live'],0)
        self.assertIn('Buradayım',self.ask(text='merhaba').json()['message'])
        self.assertEqual(self.ask(text=self.key).status_code,400)
        self.assertIn('28 ÷ 45',self.ask().json()['message'])

    def test_dashboard_enable_codex_no_api_key(self):
        with patch('cmi.ai_settings.exe',return_value='mock'),patch('cmi.ai_settings.check_codex_login') as login,patch('cmi.assistant.codex_request') as generate:
            spec=dict(provider='codex',limit=1)
            self.assertEqual(self.post(spec,'check').status_code,200)
            self.assertEqual(self.state()['live'],0)
            self.assertEqual(self.post(spec).json()['live'],1)
            self.assertEqual(login.call_count,2)
            generate.assert_not_called()
            self.assertEqual(self.post(dict(provider='rules')).json()['live'],0)
            self.assertEqual(self.ask(codex=True).status_code,400)
            generate.assert_not_called()

    def test_invalid_auth_does_not_enable(self):
        with patch('cmi.ai_settings.exe',side_effect=ValueError('İstemci yok')):
            self.assertEqual(self.post(dict(provider='codex')).status_code,400)
        self.assertEqual(self.state()['live'],0)

    def test_disabled_and_limits(self):
        with patch('cmi.ai_settings.request_json') as remote:
            self.client=self.start(0)
            self.assertEqual(self.post(self.spec).status_code,400)
            self.assertEqual(self.post(self.spec,'check').status_code,400)
            self.assertEqual(self.post(dict(provider='codex')).status_code,400)
            self.client=self.start(2)
            self.assertEqual(self.post(self.spec|dict(limit=3)).status_code,400)
            self.assertEqual(self.state()['live'],2)
            remote.assert_not_called()

    def test_key_lifetime_and_invalid_fields(self):
        self.assertEqual(self.post(self.spec, 'configure').status_code,200)
        self.assertEqual(self.state()['ai']['api_model'],'example-model')
        for bad in [dict(limit=11),dict(model='../../x'),dict(model=self.key),dict(provider='local',port=11434),
                    dict(url='https://elsewhere.invalid'),dict(key=[self.key])]:
            self.assertGreaterEqual(self.post(self.spec|bad).status_code,400)
        self.assertEqual(self.post(dict(provider='rules')).status_code,200)
        self.assertIsNone(self.state()['ai']['api_model'])
        self.post(self.spec)
        self.client=self.start()
        self.assertIsNone(self.state()['ai']['api_model'])
        self.assertEqual(self.state()['live'],0)
        for f in self.home.iterdir():
            if f.is_file():self.assertNotIn(self.key.encode(),f.read_bytes())

    def test_limit_change_reuses_only_current_key_for_same_model(self):
        self.post(self.spec)
        reuse=dict(provider='openai',reuse_revision=1,model='example-model',limit=2)
        self.assertEqual(self.post(reuse|dict(model='different')).status_code,400)
        self.assertEqual(self.post(reuse).json()['live'],2)
        self.assertEqual(self.post(reuse).status_code,400)
        self.post(dict(provider='rules'))
        self.assertEqual(self.post(reuse|dict(reuse_revision=3)).status_code,400)

    def test_unsafe_comment_falls_back_to_computed_value(self):
        self.post(self.spec)
        with patch('cmi.server.api_explanation',side_effect=ValueError('Model yorumu denetimi geçemedi')):
            result=self.ask(openai=True,api_consent=True,ai_revision=1).json()
        self.assertIn('28 ÷ 45',result['message'])
        self.assertIn('doğrulanamadı',result['warning'])
        self.assertNotIn('facts',result)
        self.assertEqual(self.state()['live'],0)

    def test_probe_without_generation(self):
        with patch('cmi.ai_settings.request_json',return_value=dict(id='example-model')) as call:
            self.assertEqual(self.post(self.spec,'check').status_code,200)
            call.assert_called_once_with(API+'/models/example-model',key=SecretStr(self.key))
            self.assertIsNone(self.state()['ai']['api_model'])
            self.assertEqual(self.state()['live'],0)

    def test_api_consent_and_non_replenishable_budget(self):
        payload={'fact':'math','comment':'Başlangıç grubunun büyüklüğü sabit tutulur.'}
        response={'status':'completed','output':[dict(type='message',content=[dict(type='output_text',text=json.dumps(payload))])]}
        with patch('cmi.ai_settings.request_json',return_value=response) as call:
            self.post(self.spec)
            self.assertEqual(self.ask(openai=True,ai_revision=1).status_code,400)
            self.assertEqual(self.ask(openai=True,api_consent=True,ai_revision=0).status_code,400)
            self.assertEqual(self.ask(codex=True,ai_revision=1).status_code,400)
            self.assertEqual(self.ask(openai=True,api_consent=True,ai_revision=1,run='other').status_code,400)
            call.assert_not_called()
            approval=dict(openai=True,api_consent=True,ai_revision=1)
            result=self.ask(**approval).json()
            self.assertEqual(result['router'],'openai')
            self.assertIn('28 ÷ 45',result['message'])
            self.assertEqual(result['comment'],payload['comment'])
            self.assertEqual(call.call_args.args[0],API+'/responses')
            body=call.call_args.kwargs['body']
            self.assertNotIn(self.key,str(body))
            self.assertFalse(body['store'])
            self.assertEqual(set(json.loads(body['input'])),{'facts','question','focus'})
            self.assertEqual(self.ask(**approval).status_code,400)
            self.assertEqual(self.post(self.spec).status_code,400)
            self.assertEqual(self.post(self.spec|dict(limit=2)).json()['live'],1)
            self.assertEqual(self.ask(**approval).status_code,400)
            call.assert_called_once()

    def test_local_only(self):
        spec=dict(provider='local',model='example-local',port=11434)
        with patch('cmi.ai_settings.request_json',return_value=dict(data=[dict(id='example-local')])) as call:
            self.assertEqual(self.post(spec,'check').status_code,200)
            call.assert_called_once_with('http://127.0.0.1:11434/v1/models')
            self.assertEqual(self.post(spec).json()['local_model'],'example-local')
            self.assertEqual(self.post(spec|dict(port=80)).status_code,422)
            self.assertEqual(self.post(spec|dict(key=self.key)).status_code,400)
            self.assertEqual(self.state()['live'],0)

    def test_errors_and_redirects_cannot_forward_or_echo_secrets(self):
        for status in [301,401,429,500]:
            requests=[]
            def fake(request):
                requests.append(request)
                self.assertEqual(request.url.host,'api.openai.com')
                return httpx.Response(status,text=self.key,headers={'Location':'https://other.invalid'})
            with self.assertRaises(ValueError) as err:
                request_json(API+'/models/example',key=SecretStr(self.key),transport=httpx.MockTransport(fake))
            self.assertEqual(len(requests),1)
            self.assertNotIn(self.key,str(err.exception))

    def test_origin_required(self):
        r=self.client.post('/api/ai/configure',json=self.spec,headers={'Origin':'https://other.invalid'})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.state()['live'],0)
