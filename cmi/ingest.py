"""Bounded local ingestion. No expressions or user-provided SQL."""
import csv, io, zipfile, hashlib, tempfile, datetime as dt, json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from collections import Counter
import duckdb
import openpyxl

FIELDS = 'event_id customer invoice at kind amount currency available'.split()
UCI_HASH='572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb'
class PublicError(ValueError):
    """Only fixed application messages may be surfaced to the dashboard."""


def check(ok,msg):
    if not ok:
        raise PublicError(msg)

def db():
    return duckdb.connect(config={'threads':2, 'memory_limit':'512MB',
        'max_temp_directory_size':'96MB','autoinstall_known_extensions':False,
        'autoload_known_extensions':False})

def money(x):
    try:
        v=Decimal(str(x))
        check(v.is_finite() and abs(v)<10**10 and v.as_tuple().exponent>=-6,'Tutar hassasiyeti')
        return int((v*100).quantize(Decimal(1),rounding=ROUND_HALF_UP))
    except InvalidOperation:
        raise PublicError('Geçersiz tutar') from None

def workbook(data,limit=50_000_000):
    with zipfile.ZipFile(data) as z:
        check(len(z.infolist())<250 and sum(i.file_size for i in z.infolist())<limit,'XLSX boyutu')
        check(not any('vbaproject' in i.lower() or 'externallinks/' in i.lower() for i in z.namelist()),'Makro / bağlantı')
    data.seek(0)
    return openpyxl.load_workbook(data,read_only=True,data_only=False,keep_links=False)

def canonical(rows,dedup=False, *, require_purchase=True):
    seen={}
    invoices={}
    currency=None
    out=[]
    counts=Counter()
    for i,row in enumerate(rows,1):
        check(i<=100000,'100.000 satır sınırı')
        check(len(row)==8,'8 alan gerekli')
        key,user,order,when,kind,value,ccy,known=[str(v if v is not None else '').strip() for v in row]
        check(all(len(v)<100 and not any(ord(c)<32 for c in v) for v in (key,user,order)),'Kimlik boyutu')
        if dedup and key in seen and seen[key]==tuple(row):
            counts['identical']+=1
            continue
        check(key and key not in seen,'Tekrarlanan veya boş olay anahtarı')
        seen[key]=tuple(row)
        check(ccy in ('GBP','TRY','EUR','USD') and (not currency or currency==ccy),'Para birimi')
        currency=ccy
        t=dt.datetime.fromisoformat(when)
        a=dt.datetime.fromisoformat(known) if known else t
        check(t.tzinfo is None and a.tzinfo is None and t<=a<=dt.datetime.now(),'Zaman sınırı')
        n=money(value)
        counts['raw_minor']+=n
        check(kind in ('purchase','refund','pending','card_closed','declined'),'İşlem türü')
        check((kind!='purchase' or (n>0 and order)) and (kind!='refund' or n<0),'Satış ve iade işareti')
        if not user:
            counts['missing_id']+=1
            counts['missing_minor']+=n
        elif kind not in ('purchase','refund'):
            counts['non_activity']+=1
            counts['inactive_minor']+=n
        else:
            if kind=='purchase':
                check(invoices.setdefault(order,(user,t))==(user,t),'Belge çelişkisi')
            counts['accepted']+=1
            counts[kind]+=1
            counts['net_minor']+=n
            out.append((user,order,t,a,n,kind=='purchase'))
    check(not require_purchase or any(x[-1] for x in out),'Uygun satış yok')
    counts['raw']=len(seen)+counts['identical']
    check(len(seen)==len(out)+counts['missing_id']+counts['non_activity'],'Satır dengesi')
    check(counts['raw_minor']==counts['net_minor']+counts['missing_minor']+counts['inactive_minor'],'Tutar dengesi')
    return out,dict(counts,currency=currency,customers=len({r[0] for r in out}),invoices=len(invoices),
                    first=str(min(r[2] for r in out)) if out else None,last=str(max(r[2] for r in out)) if out else None)

def read_table(path,dedup=False,delimiter=',',dmy=False):
    def convert(rows):
        header=next(rows,[])
        check(sorted(header)==sorted(FIELDS),'Başlık')
        order=[header.index(k) for k in FIELDS]
        for row in rows:
            check(len(row)==8,'8 alan gerekli')
            values=[row[i] for i in order]
            if dmy:
                for k in (3,7):
                    if isinstance(values[k],str) and values[k]:
                        try:values[k]=dt.datetime.strptime(values[k],'%d.%m.%Y').isoformat()
                        except ValueError:raise PublicError('GG.AA.YYYY gerekli') from None
            yield values
    check(delimiter in (',',';'),'Ayırıcı')
    path=Path(path)
    check(path.stat().st_size<=12_000_000,'12 MB sınırı')
    if path.suffix=='.xlsx':
        w=workbook(io.BytesIO(path.read_bytes()))
        try:
            check(len(w.sheetnames)==1,'Tek sayfa seçin')
            sheet=w.active
            check(sheet.max_column==8 and sheet.max_row<=100001,'Sayfa sınırı')
            def values():
                for row in sheet:
                    check(all(c.data_type!='f' for c in row),'Formül')
                    yield [c.value for c in row]
            rows=values()
            return canonical(convert(rows),dedup)
        finally:
            w.close()
    check(path.suffix=='.csv','CSV veya XLSX')
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.reader(f,strict=True,delimiter=delimiter)
        return canonical(convert(rows),dedup)

def build_uci(source,folder):
    folder=Path(folder)
    with open(source,'rb') as f:check(hashlib.file_digest(f,'sha256').hexdigest()==UCI_HASH,'UCI SHA256 değişti')
    with zipfile.ZipFile(source) as z:
        w=workbook(io.BytesIO(z.read('online_retail_II.xlsx')),800_000_000)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        p=Path(tmp)/'lines.csv'
        with p.open('w',newline='',encoding='utf8') as f:
            write=csv.writer(f).writerow
            write(['sheet','customer','invoice','stock','qty','ts','price','finger'])
            for index,s in enumerate(w):
                rows=s.values
                check(list(next(rows))==['Invoice','StockCode','Description','Quantity','InvoiceDate','Price','Customer ID','Country'],'UCI şema')
                for inv,code,descr,q,t,price,country_id,country in rows:
                    # Content includes description and country, even though neither is a feature.
                    fp=hashlib.sha256(repr((str(inv),str(code),descr,q,t,price,country_id,country)).encode()).hexdigest() if dt.date(2010,12,1)<=t.date()<=dt.date(2010,12,9) else ''
                    write((index,country_id,inv,code,q,t,price,fp))
                print(s.title,s.max_row-1,flush=True)
        w.close()
        c=db()
        c.execute("""create temp table raw as select * from read_csv(?,header=true,columns={
            'sheet':'INTEGER','customer':'VARCHAR','invoice':'VARCHAR','stock':'VARCHAR','qty':'INTEGER',
            'ts':'TIMESTAMP','price':'DECIMAL(18,6)','finger':'VARCHAR'})""",[str(p)])
        stats=c.execute('select sheet,count(*),min(ts),max(ts),count(finger) from raw group by sheet order by sheet').fetchall()
        print(stats,flush=True)
        check(stats[0][3].date()==dt.date(2010,12,9) and stats[1][2].date()==dt.date(2010,12,1),'Kesişim sınırı')
        mismatch=c.execute('select count(*) from (select finger from raw where finger is not null group by finger having countif(sheet=0)<>countif(sheet=1))').fetchone()[0]
        print('overlap mismatched fingerprints',mismatch,flush=True)
        check(not mismatch,'Kesişim farkı')
        c.execute("""create temp view classified as select *,
          case when sheet=1 and finger is not null then 'overlap'
               when customer is null then 'missing_id'
               when not regexp_matches(stock,'^[0-9]{5}[a-zA-Z]*$') then 'excluded_code'
               when price<=0 then 'nonpositive_price'
               when starts_with(upper(invoice),'C') and qty<0 then 'refund'
               when not starts_with(upper(invoice),'C') and qty>0 then 'purchase'
               else 'quarantine' end as kind, price*qty as amount from raw""")
        groups=c.execute('select kind,count(*),sum(amount) from classified group by kind order by kind').fetchall()
        print(groups,flush=True)
        check(sum(x[1] for x in groups)==1067371 and sum(x[2] for x in groups)==c.execute('select sum(price*qty) from raw').fetchone()[0],'UCI mutabakat')
        c.execute("""create temp table orders as select customer, invoice, ts, ts as known,
            round(sum(amount)*100)::bigint as minor, kind='purchase' as sale
            from classified where kind in ('purchase','refund') group by customer,invoice,ts,kind""")
        conflicts=c.execute('select count(*) from (select invoice from orders group by invoice having count(*)>1)').fetchone()[0]
        print('invoice conflicts',conflicts)
        bad=c.execute("""select count(*) from (select invoice from orders group by invoice
            having count(distinct customer)>1 or count(distinct sale)>1 or count(distinct ts::date)>1
                or max(ts)-min(ts)>interval '2 minutes')""").fetchone()[0]
        check(not bad,'UCI belge çelişkisi')
        c.execute("copy (select * from orders order by customer,invoice,ts,sale) to ? (format parquet)",[str(folder/'orders.parquet')])
        report=dict(sha256=UCI_HASH,sheets=stats,rows={k:n for k,n,_ in groups},net_gbp={k:str(a) for k,_,a in groups},conflicts=conflicts)
        (folder/'audit.json').write_text(json.dumps(report,default=str,indent=2))
        c.close()
if __name__=='__main__':
    build_uci('.local/uci.zip','.local')
