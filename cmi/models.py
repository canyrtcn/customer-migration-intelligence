"""Frozen calendar backtests. No row IDs, outcomes or future cutoffs enter features."""
from collections import defaultdict
from math import ceil, log1p, copysign
import datetime as dt
import numpy as np
from .analytics import D, STATES, month
from .ingest import check

def forecasts(h,fit,dates,active):
    obs=defaultdict(list)
    def key(t,x):
        r=x[1]+(month(t)-t).days
        return (x[0],0 if r<=active else 1 if r<=90 else 2)
    for t in h:
        end=month(t)
        if end>fit or end not in h:continue
        for u,x in h[t].items():
            y=STATES.index(h[end][u][0])
            for k in ['all',x[0],key(t,x)]:obs[k].append((u,t,y))
    def dist(rows):
        if len({r[0] for r in rows})<30 or len({r[1] for r in rows})<3:return None
        return np.bincount([r[2] for r in rows],minlength=4)/len(rows)
    table={k:dist(rows) for k,rows in obs.items()}
    result=[]
    for t in dates:
        end=month(t)
        if end not in h or not h[t]:continue
        rows=list(h[t].items())
        actual=np.eye(4)[[STATES.index(h[end][u][0]) for u,x in rows]]
        truth=actual.sum(0)
        for name,ids in [('Stok',None),('Genel',['all']*len(rows)),('Markov',[x[0] for u,x in rows]),
                         ('Takvim',[key(t,x) for u,x in rows])]:
            row=dict(t=str(t),end=str(end),model=name,n=len(rows),actual=truth.tolist(),loss=None)
            result.append(row)
            if ids is not None and any(table.get(k) is None for k in ids):continue
            probs=np.array([table[k] for k in ids]) if ids else np.eye(4)[[STATES.index(x[0]) for u,x in rows]]
            check(np.allclose(probs.sum(1),1,rtol=0,atol=1e-10),'Olasılık')
            if name in ('Markov','Takvim'):
                check(all((x[0] not in 'HA' or p[3]==0) and (x[0]!='D' or p[2]==0)
                          for (_,x),p in zip(rows,probs)),'Yasak hücre')
            counts=probs.sum(0)
            err=(counts-truth)/len(rows)
            check(abs(counts.sum()-len(rows))<=1e-10*len(rows),'Kütle')
            row.update(loss=float(err@err),counts=counts.tolist(),tv=float(abs(err).sum()/2),
                       mae=float(abs(counts-truth).mean()),brier=float(((probs-actual)**2).sum(1).mean()))
    return result

def features(x,start):
    _,r,f,m,age,_,first=x
    return [r]+[int(i==(r-1)//15) for i in range(1,6)]+[log1p(f),copysign(log1p(abs(m)/100),m),
        log1p(age),int(first<month(start))]

def risk(h,fit,dates,start,top_percent=10):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score,roc_auc_score
    from sklearn.preprocessing import StandardScaler
    def sample(ts):
        valid=[(features(x,start),x[5],u) for t in ts for u,x in h[t].items()
               if x[1]<=90 and x[4]>=30 and x[5] is not None]
        return (np.array([r[0] for r in valid]),np.array([r[1] for r in valid]),[r[2] for r in valid])
    train=[t for t in h if t+dt.timedelta(days=60)<=fit]
    X,Y,_=sample(train)
    if len(set(Y))<2:return []
    result=[]
    for model,sl in [('Oran',None),('R',slice(0,1)),('R bant',slice(1,6)),('RFM+',slice(1,None))]:
        if sl:
            scale=StandardScaler().fit(X[:,sl])
            clf=LogisticRegression(alpha=1,max_iter=500).fit(scale.transform(X[:,sl]),Y)
            check(clf.n_iter_.max()<500,'Yakınsama')
        for t in dates:
            x,y,users=sample([t])
            if len(y)==0:continue
            p=clf.predict_proba(scale.transform(x[:,sl]))[:,1] if sl else np.full(len(y),Y.mean())
            k=ceil(len(y)*top_percent/100)
            # Expected hits when ties at the boundary are broken uniformly at random.
            boundary=np.partition(p,-k)[-k]
            above=p>boundary
            hits=y[above].sum()+(k-above.sum())*y[p==boundary].mean()
            bands=[]
            for b in range(5):
                idx=(np.minimum(4,(p*5).astype(int))==b)
                bands.append([int(idx.sum()),float(p[idx].mean()),float(y[idx].mean())] if idx.any() else [0,None,None])
            q=np.clip(p,1e-15,1-1e-15)
            both=len(set(y))==2
            result.append(dict(model=model,t=str(t),n=len(y),train=len(Y),last_train=str(max(train)),k=k,
                 loss=float(np.mean((p-y)**2)),avg=float(p.mean()),rate=float(y.mean()),bands=bands,
                 logloss=float(-(y*np.log(q)+(1-y)*np.log(1-q)).mean()),
                 ap=float(average_precision_score(y,p)) if both else None,
                 auc=float(roc_auc_score(y,p)) if both else None,
                 precision=float(hits/k),recall=float(hits/y.sum()) if y.sum() else None,
                 lift=float(hits/k/y.mean()) if both else None))
    return result

def assess(valid,test,references,candidates,required,wins):
    def series(rows,m):
        return {r['t']:r['loss'] for r in rows if r['model']==m and r['loss'] is not None}
    def avg(rows,m,n):
        a=series(rows,m)
        return sum(a.values())/n if len(a)==n else None
    names=references+candidates
    val={m:avg(valid,m,required-1) for m in names}
    score={m:avg(test,m,required) for m in names}
    def pick(ms):
        return min((m for m in ms if val[m]!=None),key=val.get,default=None)
    a,b=pick(references),pick(candidates)
    success=False
    better=0
    if a and b and all(val[m]!=None and score[m]!=None for m in references+[b]):
        base=series(test,a)
        better=sum(v<base[k] for k,v in series(test,b).items())
        success=better>=wins and all(val[b]<val[m] and score[b]<score[m] for m in references)
    return dict(validation=val,test=score,reference=a,candidate=b,wins=better,passed=success,detail=test,selection=valid)

def evaluate(h,start,meta):
    if len(h)<21:return {}
    t=month(max(h),-6)
    v=month(t,-5)
    check(all(month(v,i) in h for i in range(12)),'Takvim boşluğu')
    def span(d,n):return [month(d,i) for i in range(n)]
    f=lambda d,n:forecasts(h,d,span(d,n),meta['active'])
    r=lambda d,n:risk(h,d,span(d,n),start,meta.get('top_percent',10))
    fv,rv=f(v,5),r(v,4)
    return dict(migration=assess(fv,f(t,6),['Stok','Genel'],['Markov','Takvim'],6,4),
                inactivity=assess(rv,r(t,5),['Oran','R','R bant'],['RFM+'],5,3),
                validation_start=str(v),test_start=str(t),exploratory=(meta['active'],meta.get('percentile',75),meta.get('top_percent',10))!=(45,75,10))
