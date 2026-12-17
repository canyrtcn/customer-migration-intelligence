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

from cmi.ai_settings import API, GO, GO_MODELS, GO_RESPONSES, GO_COMPLETIONS, GO_MESSAGES, request_json, provider_output, go_text
from cmi.server import create


def go_entry(model, protocol, kind='chat'):
    return dict(id=model,name=model,type=kind,recommended_api=protocol,
                modalities=dict(output=['text'] if kind=='chat' else ['embedding']))


def responses_reply(caption):
    return dict(status='completed',output=[
        dict(type='reasoning',summary=[{'text':'Not visible'}]),
        dict(type='message',role='assistant',content=[dict(type='output_text',text=caption)]),
    ])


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
        state=self.state()
        self.assertEqual(state['live'],0)
        self.assertEqual(state['about']['license'],'Apache-2.0')
        self.assertEqual(state['about']['author_url'],'https://github.com/canyrtcn')
        self.assertEqual(state['about']['repo_url'],'https://github.com/canyrtcn/customer-migration-intelligence')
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
        for bad in [dict(limit=-1),dict(model='../../x'),dict(model=self.key),dict(provider='local',port=11434),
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

    def test_model_change_reuses_key_only_for_current_provider_and_revision(self):
        self.post(self.spec)
        reuse=dict(provider='openai',reuse_revision=1,model='example-model',limit=2)
        changed=self.post(reuse|dict(model='different')).json()
        self.assertEqual(changed['live'],2)
        self.assertEqual(changed['ai']['api_model'],'different')
        self.assertEqual(self.post(reuse|dict(provider='go',reuse_revision=2)).status_code,400)
        self.assertEqual(self.post(reuse).status_code,400)
        self.post(dict(provider='rules'))
        self.assertEqual(self.post(reuse|dict(reuse_revision=3)).status_code,400)

    def test_unsafe_comment_returns_labelled_evidence_without_changing_provider(self):
        self.post(self.spec)
        with patch('cmi.server.api_explanation',side_effect=ValueError('Model yorumu denetimi geçemedi')):
            response=self.ask(openai=True,api_consent=True,ai_revision=1)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['router'],'evidence')
        self.assertIn('hesapladığı bulgu',response.json()['warning'])
        self.assertNotIn('comment',response.json())
        self.assertEqual(self.state()['ai']['provider'],'openai')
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

    def test_codex_follow_up_is_scoped_and_optional_limit_is_unbounded(self):
        spec=dict(provider='codex',model='custom-access',effort='high')
        approval=dict(codex=True,api_consent=True,language='en',conversation='e'*32,ai_revision=1)
        with patch('cmi.ai_settings.inspect_connection'),patch('cmi.assistant.exe',return_value='mock'), \
                patch('cmi.assistant.codex_request',return_value={'fact':'read','comment':'Look for repeat purchases.'}) as send:
            self.assertIsNone(self.post(spec).json()['live'])
            self.assertEqual(self.ask(**(approval|dict(api_consent=False))).status_code,400)
            send.assert_not_called()
            for i in range(12):
                res=self.ask(**approval,text=f'Explain group {i}').json()
                self.assertEqual(res['router'],'codex')
                self.assertIn('bought again',res['message'])
                self.assertEqual(send.call_args.kwargs,{'model':'custom-access','effort':'high'})
                body=json.loads(send.call_args.args[-1])
                self.assertEqual(len(body.get('previous',[])),min(i,3))
                if i:self.assertEqual(body['previous'][-1]['question'],f'Explain group {i-1}')
            for update in [dict(conversation='d'*32),dict(context=dict(view='flow')),dict(language='tr')]:
                self.assertIn('comment',self.ask(**(approval|update)).json())
                self.assertNotIn('previous',json.loads(send.call_args.args[-1]))
            self.assertNotIn('Explain group',json.dumps(self.state()))
            self.assertEqual(self.state()['ai']['used'],15)
            self.assertEqual(self.post(spec|dict(limit=16)).json()['live'],1)
            self.assertEqual(self.ask(**approval).status_code,400)
            self.assertEqual(self.ask(**(approval|dict(ai_revision=2))).status_code,200)
            self.assertNotIn('previous',json.loads(send.call_args.args[-1]))
            self.assertEqual(self.ask(**(approval|dict(ai_revision=2))).status_code,400)
            self.assertEqual(self.state()['ai']['provider'],'codex')

    def test_go_subscription_session_consent_and_quota(self):
        meters={k:dict(status='ok',percent=10) for k in ('rolling','weekly','monthly')}
        spec=dict(provider='go',key=self.key,model='muse-ember-1.1')
        approval=dict(go=True,api_consent=True,language='en',conversation='b'*32,ai_revision=1)
        calls=[]
        def mock(url,**opts):
            if url==GO_MODELS:
                self.assertFalse(opts)
                return dict(data=[go_entry(spec['model'],'responses')])
            self.assertEqual(opts['key'].get_secret_value(),self.key)
            if url==GO+'/v1/usage':return dict(usage=meters)
            self.assertEqual(url,GO_RESPONSES)
            self.assertEqual(opts['body']['model'],spec['model'])
            self.assertNotIn(self.key,str(opts['body']))
            calls.append(opts)
            self.assertFalse(opts['body']['store'])
            self.assertNotIn('text',opts['body'])
            return responses_reply('Look at the original cohort size.')
        with patch('cmi.ai_settings.request_json',side_effect=mock):
            self.assertEqual(self.post(spec,'check').status_code,200)
            self.assertEqual(self.post(spec).status_code,200)
            self.assertEqual(self.ask(go=True).status_code,400)
            self.assertEqual(self.ask(openai=True,api_consent=True,ai_revision=1).status_code,400)
            self.assertEqual(self.post(dict(provider='openai',model=spec['model'],reuse_revision=1)).status_code,400)
            self.assertFalse(calls)
            for cid in ['b','b','c']:
                result=self.ask(**(approval|dict(conversation=cid*32))).json()
                self.assertEqual(result['router'],'go')
                self.assertIn('28 ÷ 45',result['message'])
            self.assertEqual(calls[0]['session'],calls[1]['session'])
            self.assertNotEqual(calls[1]['session'],calls[2]['session'])
            self.assertNotIn(calls[0]['session'],json.dumps(self.state()))
            self.assertEqual(self.client.post('/api/chat/clear',json=dict(conversation='b'*32)).status_code,204)
            self.assertEqual(self.ask(**approval).status_code,200)
            self.assertNotEqual(calls[0]['session'],calls[3]['session'])
            self.assertNotIn('previous',json.loads(calls[3]['body']['input']))
            meters['weekly']['percent']=95
            self.assertEqual(self.ask(**approval).status_code,400)
            self.assertEqual(len(calls),4)
        for f in self.home.iterdir():
            if f.is_file():self.assertNotIn(self.key.encode(),f.read_bytes())

    def test_catalog_reads_models_without_a_model_id_or_generation(self):
        with patch('cmi.ai_settings.request_json') as call:
            call.return_value=dict(data=[go_entry('muse-ember-1.1','responses'),
                                         go_entry('deepseek-v4.1-flash','chat-completions'),
                                         go_entry('text-embedding-3-small','embeddings','embedding')])
            result=self.client.post('/api/models/go',json={})
            self.assertEqual(result.status_code,200)
            self.assertEqual({m['id'] for m in result.json()},{'muse-ember-1.1','deepseek-v4.1-flash'})
            call.assert_called_once_with(GO_MODELS)
            call.reset_mock()
            call.return_value=dict(data=[dict(id=m) for m in ('gpt-6-test','text-embedding-test')])
            self.assertEqual(self.client.post('/api/models/openai',json={}).status_code,400)
            self.assertEqual(self.client.post('/api/models/openai',json={'key':self.key}).json(),[dict(id='gpt-6-test')])
            call.assert_called_once_with(API+'/models',key=SecretStr(self.key))
            self.assertIsNone(self.state()['ai']['api_model'])
            self.assertEqual(self.state()['ai']['used'],0)

    def test_go_native_and_translated_text_replies(self):
        spec=self.spec.copy()
        from cmi.ai_settings import Connection
        spec=Connection(**(spec|dict(provider='go')))
        caption='Look at the original cohort size.'
        fixtures=[
            ('responses',GO_RESPONSES,responses_reply(caption)),
            ('chat-completions',GO_COMPLETIONS,dict(choices=[dict(finish_reason='stop',
                message=dict(role='assistant',content=[dict(type='text',text=caption)],reasoning_content='private'))])),
            ('messages',GO_MESSAGES,dict(stop_reason='end_turn',content=[
                dict(type='thinking',thinking='private'),dict(type='text',text=caption)])),
        ]
        for protocol,url,payload in fixtures:
            with self.subTest(protocol=protocol),patch('cmi.ai_settings.check_go'),patch('cmi.ai_settings.request_json',return_value=payload) as call:
                self.assertEqual(go_text(spec,'a'*32,protocol,'Write a caption.','Test'),caption)
                self.assertEqual(call.call_args.args,(url,))
                self.assertEqual(call.call_args.kwargs['session'],'a'*32)
        for result,protocol in [
            (dict(status='incomplete',output=[]),'responses'),
            (dict(choices=[dict(message=dict(content=None,reasoning_content='private'))]),'chat-completions'),
            (dict(choices=[dict(message=dict(content=caption,tool_calls=[{}]))]),'chat-completions'),
        ]:
            with self.subTest(protocol=protocol),self.assertRaises(ValueError) as exc:
                provider_output(result,protocol)
            self.assertNotIn('private',str(exc.exception))

    def test_go_request_headers_and_redirects(self):
        def fake(req):
            self.assertEqual(req.url.host,'opencode.ai')
            self.assertEqual(req.headers['x-opencode-session'],'a'*32)
            self.assertTrue(req.headers['User-Agent'].startswith('CustomerMigrationIntelligence/'))
            self.assertEqual(req.headers['Authorization'],'Bearer '+self.key)
            return httpx.Response(200,json={})
        opts=dict(key=SecretStr(self.key),body={},session='a'*32,transport=httpx.MockTransport(fake))
        request_json(GO+'/openai/v1/chat/completions',**opts)
        with self.assertRaises(ValueError):request_json(GO+'.invalid',**opts)

    def test_language_and_english_analysis(self):
        self.assertIn('lang="en"',self.client.get('/').text)
        for view in ('matrix','models','report','cohort','flow','sources'):
            reply=self.ask(language='en',text='Explain rows and columns',context={'view':view}).json()
            self.assertEqual(reply['focus'],'axes')
            self.assertNotRegex(reply['message'],'[öşçüğİı]')
        self.assertIn('28 ÷ 45',self.ask(language='en',text='How is this calculated?').json()['message'])
        self.assertEqual(self.ask(language='en',text='Set threshold to 40 days').json()['days'],40)
        self.assertEqual(self.client.post('/api/language',json={'language':'tr'}).status_code,200)
        self.assertEqual((self.home/'language').read_bytes(),b'tr')
        self.assertIn('lang="tr"',self.start().get('/').text)
        self.assertEqual(self.client.post('/api/language',json={'language':'es'}).status_code,422)

    def test_private_values_never_echo_or_reach_models(self):
        self.post(self.spec)
        with patch('cmi.server.api_explanation') as remote:
            for path in [r'C:\Users\example\file.csv','/home/example','test@example.org',self.key,'token=example','ghp_secretvalue','private/files/test.csv']:
                for params in [dict(text=path),dict(language=path),dict(context=dict(view=path))]:
                    resp=self.ask(openai=True,api_consent=True,ai_revision=1,**params)
                    self.assertIn(resp.status_code,(400,422))
                    self.assertNotIn(path,resp.text)
            remote.assert_not_called()
            remote.side_effect=ValueError(r'C:\Users\example\file.csv')
            self.assertNotIn('example',self.ask(openai=True,api_consent=True,ai_revision=1).text)
        with patch('cmi.ai_settings.inspect_connection'):
            for field in [dict(model='bad --flag'),dict(model='../../file'),dict(effort='unsafe'),dict(model=self.key)]:
                self.assertEqual(self.post(dict(provider='codex',**field)).status_code,400)

    def test_origin_required(self):
        r=self.client.post('/api/ai/configure',json=self.spec,headers={'Origin':'https://other.invalid'})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.state()['live'],0)
