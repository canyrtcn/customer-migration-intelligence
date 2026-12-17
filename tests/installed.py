"""Smoke test the installed distribution outside the checkout, without live services."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

import httpx

def verify():
    with tempfile.TemporaryDirectory(prefix='cmi-release-') as home:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('CMI_')}
        env.update(CMI_HOME=home,CMI_LIVE_REQUESTS='0',PYTHONDONTWRITEBYTECODE='1')
        location=subprocess.check_output([sys.executable,'-c',
            'import cmi; print(cmi.__file__)'],env=env,cwd=home,text=True).strip()
        assert Path(location).resolve().parent != Path(__file__).resolve().parents[1]/'cmi'
        process=subprocess.Popen([sys.executable,'-m','cmi.server','--no-browser','--watch-stdin'],
                    cwd=home,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            origin,token=process.stdout.readline().strip().split('/#')
            with httpx.Client(base_url=origin,trust_env=False,headers={'Origin':origin,'x-cmi':'1'}) as c:
                for _ in range(50):
                    try:
                        index=c.get('/')
                        break
                    except httpx.ConnectError:
                        time.sleep(.1)
                else:raise AssertionError('Service failed to start')
                assert index.status_code==200
                import re
                paths=re.findall(r'(?:href|src)="(/assets/[^"]+)"',index.text)
                assert len(paths)>=2 and all(c.get(path).status_code==200 for path in paths)
                assert c.post('/unlock',content=token).status_code==204
                state=c.get('/api/state').json()
                assert state['live']==0 and state['run']=='demo'
                assert state['providers']['ember']=='opencode-go/muse-ember-1.1'
                assert c.post('/api/mcp',json={}).json()['stock']==state['data']['months'][-1]['stock']
                raw=c.post('/api/export/demo',json={})
                with zipfile.ZipFile(io.BytesIO(raw.content)) as z:
                    info=json.loads(z.read('manifest.json'))
                    assert len(info['tables'])==8
                    for name,table in info['tables'].items():
                        assert hashlib.sha256(z.read(name+'.csv')).hexdigest()==table['sha256']
            print('Installed app, assets, authorization, bundled demo, models, MCP, BI package OK')
        finally:
            process.stdin.close()
            try:process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
        assert process.returncode==0

if __name__=='__main__':verify()
