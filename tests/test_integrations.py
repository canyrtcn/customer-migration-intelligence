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
