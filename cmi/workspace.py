import json, time, sqlite3, hashlib, tempfile, threading, uuid, gzip, os
from pathlib import Path
from contextlib import contextmanager
from .analytics import D,analyze,demo
from .ingest import check,read_table
from .integrations import Integrations
from .import_mapping import mapped_rows

BUNDLED=Path(__file__).with_name('data')
def encode(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,default=str,separators=(',',':'))
def sha(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()
def uid():return uuid.uuid4().hex

class Workspace:
    def __init__(self,root):
        self.root=Path(root).resolve()
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.lock=threading.Lock()
        self.cache={}
        self.integrations=Integrations()
        self.jobs={}
        with self.conn() as c:
            c.executescript("""
              create table if not exists runs(id text primary key,data text,created integer);
              create table if not exists active(id text,rev integer);
              create table if not exists journal(seq integer primary key,ts integer,kind text,run text,detail text);
              create table if not exists plans(id text primary key,base integer,due integer,spec text,used integer);
              create table if not exists views(id text primary key,run text,spec text,created integer);
            """)
            for name in ['demo','uci']:
                path=BUNDLED/(name+'.json')
                if path.exists():
                    c.execute('insert or ignore into runs values(?,?,?)',(name,path.read_text(encoding='utf8'),int(time.time())))
            if not c.execute('select count(*) from active').fetchone()[0]:
                c.execute("insert into active values('demo',0)")
            c.execute('delete from plans where due<?',(int(time.time()),))
    @contextmanager
    def conn(self):
        c=sqlite3.connect(self.root/'state.sqlite',timeout=5)
        try:
            with c:yield c
        finally:c.close()

    def current(self):
        with self.conn() as c:
            run,rev=c.execute('select * from active').fetchone()
            runs=c.execute("select id,json_extract(data,'$.source'),created from runs order by rowid desc limit 80").fetchall()
            logs=c.execute('select ts,kind,run,detail from journal order by seq desc limit 60').fetchall()
            views=[(i,r,json.loads(v)) for i,r,v in c.execute('select id,run,spec from views order by rowid desc limit 40')]
        self.expire()
        return dict(run=run,rev=rev,runs=runs,logs=logs,views=views,data=self.read(run))

    def expire(self):
        for key,(due,_) in list(self.cache.items()):
            if due<time.time():self.cache.pop(key,None)

    def read(self,run):
        with self.conn() as c:
            row=c.execute('select data from runs where id=?',(run,)).fetchone()
            check(row,'Sürüm bulunamadı')
            return json.loads(row[0])

    def log(self,c,kind,run,detail):
        c.execute('insert into journal(ts,kind,run,detail) values(?,?,?,?)',(int(time.time()),kind,run,detail))

    def audit(self,kind,run,detail):
        with self.conn() as c:self.log(c,kind,run,detail)

    def collect(self,source,path=None,dedup=False,delimiter=',',dmy=False,mapping=None):
        if source in ('csv','xlsx'):
            if mapping is not None:
                return mapped_rows(path,mapping,delimiter,dmy,dedup)
            return read_table(path,dedup,delimiter,dmy)
        check(not dedup and not dmy and delimiter==',','Dosya kuralı')
        if source in ('sqlite','rest'):return self.integrations.collect(source)
        raise ValueError('Kaynak')

    def stage(self,source,start,end,path=None,gaps=(),dedup=False,delimiter=',',dmy=False,mapping=None):
        check(self.lock.acquire(False),'İşlem sürüyor')
        try:return self._stage(source,start,end,path,gaps,dedup,delimiter,dmy,mapping)
        finally:self.lock.release()

    def _stage(self,source,start,end,path,gaps,dedup,delimiter,dmy,mapping):
        today=time.time()
        self.expire()
        check(not self.cache,'Önceki taslağı kapatın')
        rows,q=self.collect(source,path,dedup,delimiter,dmy,mapping)
        q.update(dedup=dedup,dmy=dmy,delimiter=delimiter if source=='csv' else None)
        check(90<=(end-start).days<=3660 and end<=D.today() and all(start<=a<b<=end for a,b in gaps),'Kapsam')
        pack=gzip.compress(encode([rows,q]).encode(),compresslevel=1,mtime=0)
        check(len(pack)<10_000_000,'Kaynak boyutu')
        token=uid()
        self.cache[token]=(today+600,pack)
        timer=threading.Timer(601,self.expire)
        timer.daemon=True
        timer.start()
        return self.plan(dict(kind='import',source=source,start=str(start),end=str(end),key=token,
            digest=hashlib.sha256(pack).hexdigest(),quality=q,gaps=[[str(a),str(b)] for a,b in gaps],active=45))

    def plan(self,spec):
        kind=spec['kind']
        check(kind in ('import','switch','analyze','view'),'İşlem')
        state=self.current()
        if kind=='switch':self.read(spec['target'])
        if kind=='analyze':
            check(type(spec['active'])==int and 32<=spec['active']<=59,'Aktif gün')
            policy=state['data']['policy']
            for key,default in [('percentile',75),('top_percent',10)]:
                if spec.get(key) is None:spec[key]=policy.get(key,default)
            check(type(spec['percentile']) is int and 60<=spec['percentile']<=90,'Yüzdelik')
            check(type(spec['top_percent']) is int and spec['top_percent'] in (5,10,15,20),'Liste yüzdesi')
            if state['data']['source']=='uci':
                check((self.root/'orders.parquet').exists(),'UCI yeniden hesaplama için yerel UCI denetimi gerekli')
        if kind=='view':
            check(spec['date'] in [m['t'] for m in state['data']['months']],'Görünüm tarihi')
        spec.update(run=state['run'],rev=state['rev'])
        key=uid()
        with self.conn() as c:
            c.execute('insert into plans values(?,?,?,?,0)',(key,state['rev'],int(time.time())+600,encode(spec)))
            self.log(c,'preview',state['run'],kind+' / '+spec.get('channel','manual')+' / '+sha(spec)[:16])
        return dict(id=key,plan={k:v for k,v in spec.items() if k!='key'},fingerprint=sha(spec)[:16])

    def dismiss(self,key):
        with self.conn() as c:
            v=c.execute('update plans set used=1 where id=? and used=0 returning spec',(key,)).fetchone()
            if v:
                spec=json.loads(v[0])
                self.cache.pop(spec.get('key'),None)
                self.log(c,'dismiss',spec['run'],spec['kind'])

    def execute(self,key,fingerprint,stop=None):
        check(self.lock.acquire(False),'İşlem sürüyor')
        stop=stop or threading.Event()
        try:
            with self.conn() as c:
                row=c.execute('update plans set used=1 where id=? and used=0 and due>=? returning spec',(key,int(time.time()))).fetchone()
                check(row,'Eski veya kullanılmış onay')
                spec=json.loads(row[0])
                check(sha(spec)[:16]==fingerprint,'Plan değişti')
                run,rev=c.execute('select * from active').fetchone()
                check(rev==spec['rev'] and run==spec['run'],'Sürüm değişti')
                kind=spec['kind']
                self.log(c,'confirmed',run,kind+' / '+spec.get('channel','manual')+' / '+fingerprint)
            try:
                check(sum(p.stat().st_size for p in self.root.rglob('*') if p.is_file())<130*1024**2,'Yerel veri bütçesi')
                check(not stop.is_set(),'İptal')
                target=run
                data=None
                if kind=='switch':
                    target=spec['target']
                    self.read(target)
                if kind in ('import','analyze'):
                    old=self.read(run)
                    policy=spec if kind=='import' else old['policy']
                    source=spec.get('source',old['source'])
                    digest=None
                    if source=='demo':rows,q=demo()
                    elif source=='uci':
                        rows=self.root/'orders.parquet'
                        with rows.open('rb') as f:
                            check(hashlib.file_digest(f,'sha256').hexdigest()==old['quality']['orders_sha256'],'UCI değişti')
                        q=old['quality']
                    else:
                        digest=spec.get('digest') or old['digest']
                        blob=self.root/(digest+'.gz')
                        if kind=='import':
                            due,pack=self.cache.pop(spec['key'])
                            check(due>=time.time(),'Süre doldu')
                        else:pack=blob.read_bytes()
                        check(hashlib.sha256(pack).hexdigest()==digest,'Kaynak değişti')
                        rows,q=json.loads(gzip.decompress(pack))
                        for r in rows:
                            import datetime
                            r[2:4]=[datetime.datetime.fromisoformat(t) for t in r[2:4]]
                    data=analyze(rows,D.fromisoformat(policy['start']),D.fromisoformat(policy['end']),spec['active'],
                         [(D.fromisoformat(a),D.fromisoformat(b)) for a,b in policy['gaps']],kind=='analyze',
                         percentile=spec.get('percentile') or 75,top_percent=spec.get('top_percent') or 10)
                    if kind=='analyze' and data['models']:data['models']['exploratory']=True
                    check(not stop.is_set(),'İptal')
                    data.update(source=source,quality=q,digest=digest)
                    target=sha(data)[:24]
                    if digest and not blob.exists():
                        temp=blob.with_suffix('.part')
                        temp.write_bytes(pack)
                        temp.replace(blob)
                with self.conn() as c:
                    check(not stop.is_set(),'İptal')
                    if data:c.execute('insert or ignore into runs values(?,?,?)',(target,encode(data),int(time.time())))
                    if kind=='view':
                        c.execute('insert into views values(?,?,?,?)',(uid(),run,encode(spec),int(time.time())))
                    check(c.execute('update active set id=?,rev=rev+1 where rev=?',(target,rev)).rowcount==1,'Eski sürüm')
                    self.log(c,'committed',target,kind+' / '+run)
                return target
            except Exception as ex:
                self.audit('failed',run,type(ex).__name__)
                raise
        finally:self.lock.release()
