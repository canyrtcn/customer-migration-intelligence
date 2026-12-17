"""Fixed, operator-configured, read-only sources."""
import sqlite3, json, os, ipaddress
from urllib.parse import urlsplit
from pathlib import Path
import httpx
from .ingest import FIELDS,check,canonical

def sql(path):
    con=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    try:
        con.execute('pragma trusted_schema=off')
        con.execute('pragma query_only=on')
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,65536)
        counter=iter(range(500))
        con.set_progress_handler(lambda: next(counter,None) is None,10000)
        return canonical(con.execute('select event_id,customer,invoice,"at",kind,amount,currency,available from cmi_events limit 100001'))
    finally:con.close()

def endpoint(url):
    parts=urlsplit(url)
    check(parts.hostname and not parts.username and not parts.password and not parts.fragment and not parts.query,'Adres')
    local=parts.hostname in ('127.0.0.1','::1')
    check(local and parts.scheme=='http' or parts.scheme=='https','HTTPS veya loopback')
    return url

def remote(url,token='',transport=None):
    endpoint(url)
    rows=[]
    cursor=None
    seen=set()
    total=0
    snapshot=None
    with httpx.Client(timeout=5,follow_redirects=False,trust_env=False,transport=transport) as client:
        for _ in range(50):
            with client.stream('GET',url,params={'cursor':cursor} if cursor else {},
                               headers={'Authorization':'Bearer '+token} if token else {}) as r:
                check(r.status_code==200,'REST '+str(r.status_code))
                check(r.headers.get('content-type','').startswith('application/json'),'REST türü')
                buf=bytearray()
                for chunk in r.iter_bytes(16384):
                    total+=len(chunk)
                    check(total<=12000000,'REST boyutu')
                    buf.extend(chunk)
                page=json.loads(buf)
            if cursor is not None or page['next'] is not None:
                stamp=page.get('snapshot')
                check(isinstance(stamp,str) and 0<len(stamp)<=128 and snapshot in (None,stamp),'Tutarsız kesit')
                snapshot=stamp
            for row in page['events']:
                check(set(row)==set(FIELDS) and len(rows)<100000,'REST şema')
                rows.append([row[k] for k in FIELDS])
            cursor=page['next']
            if cursor is None:return canonical(rows)
            check(isinstance(cursor,str) and 0<len(cursor)<512 and cursor not in seen,'Sayfa döngüsü')
            seen.add(cursor)
    raise ValueError('Sayfa sınırı')
