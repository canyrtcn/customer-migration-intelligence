"""Fixed, operator-configured, read-only sources."""
import sqlite3, json, time
from urllib.parse import urlsplit
from pathlib import Path
import httpx
from .ingest import FIELDS,check,canonical,PublicError

def sql(path, *, probe=False):
    file=Path(path)
    check(file.is_absolute() and file.is_file(),'Var olan bir SQLite dosyasının tam yolunu girin.')
    con=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    try:
        con.execute('pragma trusted_schema=off')
        con.execute('pragma query_only=on')
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,65536)
        counter=iter(range(500))
        con.set_progress_handler(lambda: next(counter,None) is None,10000)
        query='select event_id,customer,invoice,"at",kind,amount,currency,available from cmi_events'
        return canonical(con.execute(query+(' limit 1' if probe else ' limit 100001')), require_purchase=not probe)
    finally:con.close()

def endpoint(url):
    parts=urlsplit(url)
    check(parts.hostname and parts.username is None and parts.password is None and not parts.fragment and not parts.query
          and all(ord(c)>32 and c!='\\' for c in url),'Adres')
    local=parts.hostname in ('127.0.0.1','::1')
    check(local and parts.scheme=='http' or parts.scheme=='https','HTTPS veya loopback HTTP adresi kullanın.')
    return url

def remote(url,token='',transport=None, *, probe=False, rest_format='paginated', rows_path='', auth='bearer'):
    endpoint(url)
    check(rest_format in ('paginated','array') and auth in ('bearer','api_key'),'REST şema')
    headers={}
    if token:
        headers={'X-API-Key':token} if auth=='api_key' else {'Authorization':'Bearer '+token}
    rows=[]
    fields=set(FIELDS)
    cursor=None
    seen=set()
    total=0
    snapshot=None
    deadline=time.monotonic()+(10 if probe else 60)
    with httpx.Client(timeout=5,follow_redirects=False,trust_env=False,transport=transport) as client:
        for _ in range(50):
            with client.stream('GET',url,params={'cursor':cursor} if cursor else {},headers=headers) as r:
                check(r.status_code==200,'REST '+str(r.status_code))
                check(r.headers.get('content-type','').startswith('application/json'),'REST türü')
                buf=bytearray()
                for chunk in r.iter_bytes(16384):
                    check(time.monotonic()<=deadline,'REST zaman aşımı.')
                    total+=len(chunk)
                    check(total<=12000000,'REST boyutu')
                    buf.extend(chunk)
                page=json.loads(buf)
            if rest_format=='array':
                events=page
                for key in rows_path.split('.') if rows_path else ():
                    check(isinstance(events,dict) and key in events,'JSON liste yolu bulunamadı.')
                    events=events[key]
                cursor=None
            else:
                check(isinstance(page,dict) and 'next' in page,'REST şema')
                events=page.get('events')
                if cursor is not None or page['next'] is not None:
                    stamp=page.get('snapshot')
                    check(isinstance(stamp,str) and 0<len(stamp)<=128 and snapshot in (None,stamp),'Tutarsız kesit')
                    snapshot=stamp
                cursor=page['next']
            check(isinstance(events,list),'Yanıt bir JSON olay listesi içermiyor.')
            for row in events:
                check(isinstance(row,dict) and len(rows)<100000,'REST şema')
                expected=(fields-{'available'}).issubset(row) if rest_format=='array' else set(row)==fields
                check(expected and all(not isinstance(row.get(key),(dict,list,bool)) for key in FIELDS),'REST şema')
                rows.append([row.get(key) for key in FIELDS])
            if probe:
                check(cursor is None or isinstance(cursor,str) and 0<len(cursor)<512,'REST şema')
                return canonical(rows, require_purchase=False)
            if cursor is None:return canonical(rows)
            check(isinstance(cursor,str) and 0<len(cursor)<512 and cursor not in seen,'Sayfa döngüsü')
            seen.add(cursor)
    raise PublicError('Sayfa sınırı')
