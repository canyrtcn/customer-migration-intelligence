"""Release-only checks. Never contact a real provider."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import os

from fastapi.testclient import TestClient
from cmi.server import create
from cmi.assistant import MODELS, go_args, quota

class GoRelease(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        url='http://127.0.0.1:62117'
        with patch.dict(os.environ,{'CMI_LIVE_REQUESTS':'2'}):
            self.client=TestClient(create(self.home,url,'test'),base_url=url)
        self.addCleanup(self.client.close)
        self.client.headers.update({'Origin':url,'x-cmi':'1'})
        self.assertEqual(self.client.post('/unlock',content='test').status_code,204)
        self.fake=patch('cmi.server.design',return_value=('flow','ses_example'))
        self.design=self.fake.start()
        self.addCleanup(self.fake.stop)

    def state(self):
        return self.client.get('/api/state').json()

    def chart(self,**params):
        req={'run':'demo','provider':'ember','topic':'migration','consent':True,'ai_revision':0}
        return self.client.post('/api/chart',json=req|params)

    def test_exact_models(self):
        providers=self.state()['providers']
        self.assertEqual(providers['ember'],'opencode-go/muse-ember-1.1')
        self.assertEqual({x for x in providers.values() if x.startswith('opencode-go/')},
                         {'opencode-go/deepseek-v4.1-flash','opencode-go/muse-ember-1.1'})
        self.assertIn('--session',go_args(providers['ember'],'ses_example'))
        self.assertEqual(self.chart(provider='claude').status_code,422)
        self.assertEqual(self.chart(provider='unregistered').status_code,422)
        self.design.assert_not_called()

    def test_resume_cache_and_budget(self):
        self.assertEqual(self.chart(resume=True).status_code,400)
        self.assertFalse(self.chart().json()['cached'])
        self.assertEqual(self.state()['resumable'],['ember'])
        self.assertEqual(self.state()['cached'],['ember/migration'])
        self.assertEqual(self.chart(provider='deepseek',resume=True).status_code,400)
        self.assertEqual(self.chart(resume=True).status_code,200)
        self.design.assert_called_with('ember','migration','ses_example')
        self.assertTrue(self.chart(cached_only=True).json()['cached'])
        self.assertEqual(self.chart(topic='cohorts').status_code,400)
        self.assertEqual(self.design.call_count,2)
        self.assertEqual(self.state()['live'],0)
        self.assertNotIn('ses_example',json.dumps(self.state()))

    def test_cache_and_run_must_match(self):
        self.assertEqual(self.chart(run='uci').status_code,400)
        self.assertEqual(self.chart(cached_only=True).status_code,400)
        self.assertEqual(self.chart(consent=False).status_code,400)
        self.assertEqual(self.chart(ai_revision=9).status_code,400)
        self.assertEqual(self.state()['live'],2)
        self.design.assert_not_called()

    def test_provider_error_never_retries(self):
        self.design.side_effect=RuntimeError('private-message')
        failed=self.chart()
        self.assertEqual(failed.status_code,400)
        self.assertNotIn('private-message',failed.text)
        self.design.assert_called_once()
        self.assertEqual(self.state()['live'],1)
        self.assertEqual(self.state()['cached'],[])

    def test_quota_fails_closed(self):
        meters={k:dict(percent=1,limited=False) for k in ['rolling','weekly','monthly']}
        quota({'data':{'go':meters}})
        for k in meters:
            for level in [dict(percent=95,limited=False),dict(percent=2,limited=True)]:
                with self.assertRaises(ValueError):quota({'data':{'go':meters|{k:level}}})

    def test_local_view_still_default(self):
        with patch.dict(os.environ,{'CMI_LIVE_REQUESTS':'0'}):
            api=create(self.home,'http://127.0.0.1:62117','x')
        with TestClient(api,base_url=self.client.base_url) as c:
            c.headers.update({'Origin':'http://127.0.0.1:62117','x-cmi':'1'})
            c.post('/unlock',content='x')
            self.assertEqual(c.get('/api/state').json()['live'],0)
            self.assertEqual(c.post('/api/chart',json={'provider':'ember','topic':'migration','run':'demo'}).status_code,400)
        self.design.assert_not_called()
