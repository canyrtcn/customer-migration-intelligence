"""Point-in-time panel and stock/flow accounting. Dates are local, end exclusive."""
import datetime as dt
import random
from collections import Counter, defaultdict
from pathlib import Path

from .ingest import db, check, canonical

D=dt.date
STATES='HACD'
def month(t,n=1):
    y,m=divmod(t.year*12+t.month-1+n,12)
    return D(y,m+1,1)

def demo():
    rng=random.Random(29)
    data=[]
    for uid in range(690):
        t=D(2009,12,1)+dt.timedelta(days=rng.randrange(480))
        pace=rng.choice([6,14,28,50,80])
        while t<D(2011,12,10):
            key=str(len(data))
            amount=rng.randrange(9,850)
            for kind,value in [('pending',amount),('purchase',amount)]+([('refund',-amount)] if rng.random()<.06 else []):
                data.append((str(len(data)),str(uid),key,t,kind,value,'TRY',''))
            t+=dt.timedelta(days=max(1,round(rng.expovariate(1/pace)))+(120 if rng.random()<.08 else 0))
    return canonical(data)

def policy(r,f,m,cut,active=45):
    return 'D' if r>90 else 'C' if r>active else 'H' if f>=cut[0] and m>=cut[1] else 'A'

def panel(source,start,end,active=45,gaps=(),percentile=75):
    check(type(percentile) is int and 60<=percentile<=90,'Yüzdelik (60–90)')
    check(32<=active<=59 and start<end and (end-start).days<=3660,'Kapsam / aktif gün (32–59)')
    c=db()
    try:
        if isinstance(source,Path):
            c.execute("""create temp table ev as select customer,invoice,max(ts) ts,max(known) known,
                sum(minor)::bigint minor,sale from read_parquet(?) group by customer,invoice,sale
                having count(distinct ts::date)=1""",[str(source)])
            check(c.execute('select sum(minor) from ev').fetchone()==c.execute('select sum(minor) from read_parquet(?)',[str(source)]).fetchone(),'Belge tutarı')
        else:
            c.execute('create temp table ev(customer varchar,invoice varchar, ts timestamp, known timestamp, minor bigint,sale boolean)')
            for j in range(0,len(source),10000):
                c.execute('insert into ev select unnest(?),unnest(?),unnest(?),unnest(?),unnest(?),unnest(?)',
                          [list(v) for v in zip(*source[j:j+10000])])
        check(c.execute('select min(ts)::date>=? and max(ts)::date<? from ev',[start,end]).fetchone()[0],'Olay kapsam dışında')
        count=c.execute('select count(distinct customer) from ev').fetchone()[0]
        check(count*((end-start).days//28+1)<800000,'Panel boyutu')
        t=month(start,0)
        dates=[]
        while t<=end:
            if (t-start).days>=90 and (start!=D(2009,12,1) or t>=D(2010,4,1)): dates.append(t)
            t=month(t)
        check(len(dates)>0,'En az 90 günlük kapsama ve bir ay başına ihtiyaç var')
        def complete(a,b):
            return not any(a<hi and b>lo for lo,hi in gaps)
        # Only known historical rows enter features. Label lookup is independent.
        c.execute('create temp table dates as select unnest(?)::date as cutoff',[dates])
        c.execute("""create temp table hist as
            select cutoff,customer,
                cutoff-max(ts::date) filter(sale) as r,
                count(distinct invoice) filter(sale and ts>=cutoff-90) as f,
                coalesce(sum(minor) filter(ts>=cutoff-90),0)::bigint as m,
                min(ts::date) filter(sale) as first_day
            from dates join ev on ts<cutoff and known<cutoff
            group by cutoff,customer having countif(sale)>0""")
        # Conservative maturity: all sales in the target interval must be observable.
        rows=c.execute("""with outcomes as
           (select cutoff,customer,count(*) n from dates join ev
           on ts>=cutoff and ts<cutoff+60 and sale group by cutoff,customer)
           select h.*,coalesce(n,0)=0 from hist h left join outcomes using(cutoff,customer)
           order by cutoff,customer""").fetchall()
        late=c.execute("select countif(known>ts) from ev").fetchone()[0]
        ok=[t for t in dates if complete(t-dt.timedelta(days=90),t)]
        check(ok,'Tam kesit yok')
        sub=[x for x in rows if x[0]==ok[0] and x[2]<=active]
        def q(i):
            return sorted(x[i] for x in sub)[(percentile*len(sub)-1)//100] if sub else 0
        cut=max(2,q(3)),q(4)
        if cut[1]<=0: cut=10**9,0
        hist={t:{} for t in dates}
        for t,u,r,f,m,first,y in rows:
            s=policy(r,f,m,cut,active) if t in ok else '?'
            if s!='?': check((s=='D')==(f==0),'R/F')
            mature=t+dt.timedelta(days=60)
            label=int(y) if t in ok and mature<=end and complete(t,mature) and not late else None
            hist[t][u]=(s,r,f,m,(t-first).days,label,first)
        cohorts=[]
        for row in c.execute("""with sales as (select distinct customer, date_trunc('month',ts)::date m from ev where sale and known<?),
            origin as (select customer,min(m) f from sales group by customer)
            select f,m,count(*) from origin join sales using(customer) group by f,m order by f,m""",[end]).fetchall():
            f,m,n=row
            if f>=start and month(m)<=end and complete(f,month(m)) and not late:
                cohorts.append([str(f),str(m),n])
        return hist,dict(active=active,percentile=percentile,f=cut[0] if cut[0]<10**9 else None,m=cut[1],fit=str(ok[0]),late=late,
                         start=str(start),end=str(end),gaps=[[str(a),str(b)] for a,b in gaps]),cohorts
    finally:
        c.close()

def balance(before,after,exits=(),entries=None):
    origin=Counter(before.values())
    target=Counter(after.values())
    mat=[[0]*4 for _ in STATES]
    extra={k:[0]*4 for k in ('new','exit','lost','back')}
    for u in before.keys()|after.keys():
        a,b=before.get(u,'?'),after.get(u,'?')
        i,j=STATES.find(a),STATES.find(b)
        if i>=0 and j>=0: mat[i][j]+=1
        elif i>=0: extra['exit' if u in exits else 'lost'][i]+=1
        elif j>=0: extra['new' if u not in before and (entries is None or u in entries) else 'back'][j]+=1
    for i,s in enumerate(STATES):
        check(sum(mat[i])+extra['lost'][i]+extra['exit'][i]==origin[s],'Başlangıç farkı')
        check(sum(r[i] for r in mat)+extra['new'][i]+extra['back'][i]==target[s],'Hedef farkı')
    return mat,extra

def summarize(hist,meta,cohorts):
    months=[]
    for t,h in hist.items():
        cnt=Counter(x[0] for x in h.values())
        curr={u:x[0] for u,x in h.items()}
        valid=not any(t-dt.timedelta(days=90)<D.fromisoformat(b) and t>D.fromisoformat(a) for a,b in meta['gaps'])
        snap=dict(t=str(t),stock=[cnt[s] for s in STATES] if valid else None,unknown=cnt['?'],
                  volume=[sum(x[3] for x in h.values() if x[0]==s) for s in STATES] if valid else None)
        prev=month(t,-1)
        if prev in hist:
            m,e=balance({u:x[0] for u,x in hist[prev].items()},curr,entries={u for u,x in h.items() if x[6]>=prev})
            if not meta['late']:check(m[0][3]+m[1][3]+m[3][2]==0,'Yapısal sıfır')
            snap.update(flow=e,origin=str(prev),matrix=m if valid and months[-1]['stock'] is not None else None)
            if snap['matrix'] is not None:
                denom=[sum(row) for row in m]
                returns=m[3][0]+m[3][1]
                snap['kpi']=dict(paired=sum(denom),denominators=denom,
                    rates=[[n/d if d else None for n in row] for d,row in zip(denom,m)],
                    returning=returns,return_rate=returns/denom[3] if denom[3] else None,
                    entering_d=sum(row[3] for row in m[:3]),
                    delta=[n-before for n,before in zip(snap['stock'],months[-1]['stock'])])
        months.append(snap)
    return dict(months=months,policy=meta,cohorts=cohorts)

def analyze(source,start,end,active=45,gaps=(),experiment=False,percentile=75,top_percent=10):
    check(type(top_percent) is int and top_percent in (5,10,15,20),'Liste yüzdesi')
    from .models import evaluate
    h,meta,cohorts=panel(source,start,end,active,gaps,percentile)
    meta['top_percent']=top_percent
    out=summarize(h,meta,cohorts)
    out['models']=evaluate(h,start,meta) if experiment and not (gaps or meta['late']) else {}
    return out
