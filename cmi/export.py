import csv,io,zipfile,hashlib,json
from .analytics import STATES

def tables(out):
    yield 'state',['state','label'],list(zip(STATES,['Yüksek aktif','Aktif','Soğuyan','Hareketsiz']))
    stocks,moves,flows,forecast,actual,metrics=[],[],[],[],[],[]
    for s in out['months']:
        for i,a in enumerate(STATES):
            if s['stock'] is not None:
                stocks.append([s['t'],a,s['stock'][i],s['volume'][i],out['quality']['currency']])
            if s.get('flow'):
                flows.append([s['origin'],s['t'],a,*[s['flow'][v][i] for v in ('new','exit','lost','back')]])
            if s.get('matrix'):
                row=s['matrix'][i]
                for b,n in zip(STATES,row):
                    moves.append([s['origin'],s['t'],a,b,n,n/sum(row) if sum(row) else None,
                                 int(a+b in ('HD','AD','DC') and not out['policy']['late'])])
    for task in ('migration','inactivity'):
        for r in out['models'].get(task,{}).get('detail',[]):
            metrics.append([task,r['t'],r['model'],r['n'],*[r.get(k) for k in ('loss','brier','mae','ap','lift','auc','rate','avg')]])
            if 'counts' in r:
                for i,a in enumerate(STATES):
                    forecast.append([r['t'],r['end'],a,r['model'],r['counts'][i]])
                    if r['model']=='Stok':actual.append([r['t'],r['end'],a,r['actual'][i]])
    yield 'stock',['date','state','people','volume_minor','currency'],stocks
    yield 'transition',['origin','date','from_state','to_state','people','rate','structural_zero'],moves
    yield 'flow',['origin','date','state','entry','exit','lost','back'],flows
    yield 'cohort',['first_month','month','customers'],out['cohorts']
    yield 'forecast',['origin','date','state','model','expected'],forecast
    yield 'actual',['origin','date','state','observed'],actual
    yield 'evaluation',['task','date','model','n','primary_loss','multiclass_brier','mae','ap','lift','auc','rate','prediction'],metrics

def package(run,out):
    raw=io.BytesIO()
    manifest=dict(run=run,policy=out['policy'],source=out['source'],schema=1,tables={})
    with zipfile.ZipFile(raw,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,cols,rows in tables(out):
            stream=io.StringIO(newline='')
            w=csv.writer(stream)
            w.writerow(['run',*cols])
            w.writerows(['run-'+run,*row] for row in rows)
            data=stream.getvalue().encode('utf-8-sig')
            z.writestr(name+'.csv',data)
            manifest['tables'][name]=dict(rows=len(rows),sha256=hashlib.sha256(data).hexdigest())
        z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
    return raw.getvalue()
