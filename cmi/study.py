import json, hashlib
from pathlib import Path
from .analytics import analyze,D,demo
def run():
    root=Path('.local')
    for name in ['demo','uci']:
        if name=='demo':
            src,quality=demo()
        else:
            src=root/'orders.parquet'
            quality=dict(json.loads((root/'audit.json').read_text()),currency='GBP')
            with src.open('rb') as f:quality['orders_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
        out=analyze(src,D(2009,12,1),D(2011,12,10),experiment=True)
        out.update(quality=quality,source=name)
        print(name,out['policy'],out['months'][-1],flush=True)
        for task in ['migration','inactivity']:
            print(task,{k:v for k,v in out['models'][task].items() if k not in ('detail','selection')},flush=True)
        (root/(name+'.json')).write_text(json.dumps(out,ensure_ascii=False,allow_nan=False),encoding='utf8')
if __name__=='__main__':run()
