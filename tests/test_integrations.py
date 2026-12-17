"""Exercise new connector settings through the same API the browser uses."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from cmi.ingest import FIELDS, PublicError
from cmi.mcp import LEGACY, TOOLS, VERSION
from cmi.mcp_http import http_snapshot
from cmi.server import create

ROW = ['first','test-customer','invoice','2024-01-01','purchase','35','TRY','']


class IntegrationSettings(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        origin='http://127.0.0.1:5988'
        self.client=self.enterContext(TestClient(create(self.root,origin,'entry'),base_url=origin,
                                                 headers={'Origin':origin,'x-cmi':'1'}))
        self.assertEqual(self.client.post('/unlock',content='entry').status_code,204)

    def post(self,operation,**spec):
        return self.client.post('/api/integrations/'+operation,json=spec)

    def test_sqlite_settings_feed_import_preview_without_exposing_path(self):
        path=self.root/'private_db.sqlite'
        con=sqlite3.connect(path)
        try:
            with con:
                con.execute('create table cmi_events('+','.join(FIELDS)+')')
                con.execute('insert into cmi_events values(?,?,?,?,?,?,?,?)',ROW)
        finally:
            con.close()
        spec=dict(kind='sqlite',address=str(path))
        self.assertEqual(self.post('check',**spec).json()['detail']['rows'],1)
        self.assertEqual(self.post('save',**spec).json()['connections'],['sqlite'])
        self.assertEqual(self.post('save',kind='sqlite',address=str(path.with_suffix('.missing'))).status_code,400)
        state=self.client.get('/api/state')
        self.assertNotIn(str(path),state.text)
        self.assertNotIn(path.name,state.text)
        self.assertEqual(state.json()['integrations']['sources']['sqlite'],'session')
        preview=self.client.post('/api/stage?source=sqlite&start=2024-01-01&end=2024-06-01',content='')
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertEqual(preview.json()['plan']['quality']['customers'],1)
        self.assertEqual(self.client.get('/api/state').json()['run'],'demo')
        self.assertEqual(self.post('disconnect',kind='sqlite').json()['connections'],[])
        self.assertEqual(self.client.post('/api/dismiss/'+preview.json()['id'],json={}).status_code,200)

    def test_rest_connection_keeps_token_and_url_server_side(self):
        payload=dict(events=[dict(zip(FIELDS,ROW))],next=None)
        origin='https://events.invalid/source'
        token='fixture-only-access-value'
        with patch('cmi.connectors.httpx.Client',return_value=httpx.Client(
                transport=httpx.MockTransport(lambda req: self.rest_response(req,origin,token,payload)))):
            # Integration-level request validation and configuration. The stream itself has separate tests.
            response=self.post('save',kind='rest',address=origin,token=token)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['connections'],['rest'])
        output=response.text+self.client.get('/api/state').text
        self.assertNotIn(origin,output)
        self.assertNotIn(token,output)
        self.assertEqual(self.post('save',kind='rest',address='https://events.invalid/?credential=fixture').status_code,400)

    @staticmethod
    def rest_response(request,origin,token,payload):
        assert request.method=='GET' and str(request.url)==origin
        assert request.headers['authorization']=='Bearer '+token
        return httpx.Response(200,json=payload)

    def test_mcp_schema_must_be_confirmed_before_use(self):
        fake_pin='a'*64
        spec=dict(kind='mcp',mode='http',address='https://mcp.invalid/connect',token='fixture-only-token',tool='snapshot')
        with patch('cmi.integrations.http_snapshot',side_effect=[
                {'fingerprint':fake_pin},{'fingerprint':fake_pin},{'fingerprint':fake_pin},{'stock':[1,2,3,4]}]) as call:
            self.assertEqual(self.post('save',**spec).status_code,400)
            self.assertEqual(self.client.get('/api/state').json()['integrations']['mcp'],'demo')
            probed=self.post('check',**spec).json()['detail']['fingerprint']
            self.assertEqual(probed,fake_pin)
            saved=self.post('save',**spec,fingerprint=probed)
            self.assertEqual(saved.json()['info']['mcp'],'http')
            self.assertEqual(self.client.post('/api/mcp',json={}).json(),{'stock':[1,2,3,4]})
            call.assert_called_with(spec['address'],spec['token'],'snapshot',fake_pin)
        self.assertNotIn(spec['token'],self.client.get('/api/state').text)
        self.assertEqual(self.post('disconnect',kind='mcp').json()['info']['mcp'],'demo')

    def test_fastapi_array_rows_path_and_api_key_auth(self):
        origin='https://fastapi.invalid/events'
        token='fixture-fastapi-key-987654'
        item=dict(event_id='fa1',customer='c1',invoice='inv1',at='2024-01-10',
                  kind='purchase',amount=120.5,currency='TRY',extra_column='ignored')
        def serve(req):
            self.assertEqual(req.method,'GET')
            self.assertEqual(str(req.url),origin)
            self.assertEqual(req.headers.get('x-api-key'),token)
            self.assertNotIn('authorization',req.headers)
            return httpx.Response(200,json={'data':{'items':[item]}})
        spec=dict(kind='rest',address=origin,token=token,rest_format='array',rows_path='data.items',auth='api_key')
        self.assertEqual(self.post('check',kind='rest',address=origin,auth='api_key').status_code,400)
        self.assertEqual(self.post('check',kind='rest',address=origin,rest_format='paginated',rows_path='data.items').status_code,400)
        real_client=httpx.Client
        with patch('cmi.connectors.httpx.Client',side_effect=lambda **kw: real_client(
                transport=httpx.MockTransport(serve))):
            probed=self.post('check',**spec)
            self.assertEqual(probed.status_code,200,probed.text)
            self.assertEqual(probed.json()['detail']['rows'],1)
            saved=self.post('save',**spec)
            self.assertEqual(saved.status_code,200,saved.text)
            self.assertEqual(saved.json()['info']['rest'],{'format':'array','auth':'api_key'})
            output=saved.text+self.client.get('/api/state').text
            self.assertNotIn(origin,output)
            self.assertNotIn(token,output)
            self.assertNotIn('data.items',output)
            preview=self.client.post('/api/stage?source=rest&start=2024-01-01&end=2024-06-01',content='')
            self.assertEqual(preview.status_code,200,preview.text)
            self.assertEqual(preview.json()['plan']['quality']['customers'],1)
            self.assertEqual(preview.json()['plan']['quality']['net_minor'],12050)
            self.assertEqual(self.client.post('/api/dismiss/'+preview.json()['id'],json={}).status_code,200)

    def test_fastapi_root_array_rejects_bad_types_and_guards_credentials(self):
        origin='https://fastapi.invalid/list'
        token='fixture-secret-integration-token'
        valid_row=dict(event_id='fa2',customer='c2',invoice='inv2',at='2024-02-01',
                       kind='purchase',amount=50,currency='TRY')
        bad_row=dict(valid_row,customer={'nested':True})
        with patch('cmi.connectors.httpx.Client',return_value=httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(200,json=[bad_row])))):
            self.assertEqual(self.post('check',kind='rest',address=origin,rest_format='array').status_code,400)
        with patch('cmi.connectors.httpx.Client',return_value=httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(200,json=[valid_row])))):
            saved=self.post('save',kind='rest',address=origin,token=token,rest_format='array')
            self.assertEqual(saved.status_code,200,saved.text)
        # Active integration token must be blocked in chat prompts and cannot leak into AI reports.
        self.assertEqual(self.client.post('/api/ask',json=dict(
            run='demo',date='2011-12-01',text=f'Check {token} please',context=dict(view='flow'))).status_code,400)
        self.assertEqual(self.post('check',kind='sqlite',address=str(self.root/'a.sqlite'),rest_format='array').status_code,400)
        self.assertEqual(self.post('check',kind='mcp',mode='demo',rows_path='items').status_code,400)
        # Ensure integration token cannot leak through AI decision report commentary either.
        import os
        from cmi.ai_settings import ModelOutput
        key='sk-'+'fakeTestOnly'*4
        env={k:v for k,v in os.environ.items() if not k.startswith('CMI_')}
        origin_app='http://127.0.0.1:5989'
        with patch.dict(os.environ,env,clear=True):
            app_client=self.enterContext(TestClient(create(self.root/'report-guard',origin_app,'entry'),
                                                    base_url=origin_app,
                                                    headers={'Origin':origin_app,'x-cmi':'1'}))
        self.assertEqual(app_client.post('/unlock',content='entry').status_code,204)
        with patch('cmi.connectors.httpx.Client',return_value=httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(200,json=[valid_row])))):
            self.assertEqual(app_client.post('/api/integrations/save',json=dict(
                kind='rest',address=origin,token=token,rest_format='array')).status_code,200)
        self.assertEqual(app_client.post('/api/ai/configure',json=dict(
            provider='openai',model='example-model',key=key,limit=1)).status_code,200)
        with patch('cmi.server.report_text',return_value=ModelOutput(f'[summary]\nLeaked {token}.')):
            rep=app_client.post('/api/report/generate',json=dict(
                run='demo',date='2011-12-01',language='en',revision=1,consent=True))
            self.assertEqual(rep.status_code,400)
            self.assertNotIn(token,rep.text)


class StreamableHTTP(unittest.TestCase):
    def test_modern_sse_and_legacy_sessions(self):
        for legacy in [False,True]:
            methods=[]
            def serve(req):
                payload=json.loads(req.content)
                method=payload['method']
                methods.append(method)
                self.assertEqual(req.headers['authorization'],'Bearer fixture')
                if legacy and method=='server/discover':
                    return httpx.Response(400,json={'jsonrpc':'2.0','id':payload['id'],'error':{'code':-32022}})
                if legacy:
                    self.assertEqual(req.headers['mcp-protocol-version'],LEGACY[0])
                    if method!='initialize':self.assertEqual(req.headers['mcp-session-id'],'fixture-session')
                else:
                    self.assertEqual(req.headers['mcp-protocol-version'],VERSION)
                    self.assertEqual(req.headers['mcp-method'],method)
                if method=='server/discover':
                    result=dict(supportedVersions=[VERSION],capabilities={'tools':{}})
                elif method=='initialize':
                    result=dict(protocolVersion=LEGACY[0],capabilities={'tools':{}})
                elif method=='notifications/initialized':
                    self.assertNotIn('id',payload)
                    return httpx.Response(202)
                elif method=='tools/list':
                    result=dict(tools=[TOOLS[0]])
                else:
                    self.assertEqual(method,'tools/call')
                    if not legacy:self.assertEqual(req.headers['mcp-name'],'snapshot')
                    self.assertEqual(payload['params']['arguments'],{})
                    result=dict(structuredContent={'stock':[2,3,5,7]})
                response=dict(jsonrpc='2.0',id=payload['id'],result=result)
                if method=='tools/list' and not legacy:
                    return httpx.Response(200,headers={'Content-Type':'text/event-stream'},
                                          content='event: message\r\ndata: '+json.dumps(response)+'\r\n\r\n')
                return httpx.Response(200,json=response,
                                      headers={'Mcp-Session-Id':'fixture-session'} if method=='initialize' else {})
            with self.subTest(legacy=legacy):
                args=('https://peer.invalid/mcp','fixture','snapshot')
                opts=dict(transport=httpx.MockTransport(serve))
                digest=http_snapshot(*args,**opts)['fingerprint']
                self.assertNotIn('tools/call',methods)
                with self.assertRaises(PublicError):
                    http_snapshot(*args,'0'*64,**opts)
                self.assertNotIn('tools/call',methods)
                self.assertEqual(http_snapshot(*args,digest,**opts),{'stock':[2,3,5,7]})
                self.assertEqual(methods.count('tools/call'),1)
