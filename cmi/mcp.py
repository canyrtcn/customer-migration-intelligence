"""Minimal local stdio binding. External programs are operator configuration only."""
import os, sys, json, subprocess, hashlib
from pathlib import Path
from .ingest import check
from . import __version__

VERSION='2026-07-28'
LEGACY=['2025-11-25','2025-06-18','2025-03-26']
INFO={'name':'cmi','version':__version__}
PREFIX='io.modelcontextprotocol/'
SCHEMA={'type':'object','properties':{},'additionalProperties':False}
TOOLS=[dict(name=k,description=v,inputSchema=SCHEMA,annotations={'readOnlyHint':True})
       for k,v in [('snapshot','Last aggregate stock H, A, C, D'),('migration','Last paired transition counts'),
                   ('evaluation','Temporal test summary')]]
def evidence(data,name):
    m=data['months'][-1]
    base={'date':m['t'],'scope':data['source'],'unit':data['quality']['currency'],'active_days':data['policy']['active']}
    if name=='snapshot':return dict(base,stock=m['stock'],unknown=m['unknown'])
    if name=='migration':return dict(base,matrix=m.get('matrix'),origin=m.get('origin'),flow=m.get('flow'))
    if name=='evaluation':return dict(base,test={k:v['test'] for k,v in data['models'].items() if isinstance(v,dict)})
    raise ValueError('Tool denied')

def respond(req,data,legacy=False):
    res=dict(jsonrpc='2.0',id=req.get('id'))
    p=req.get('params',{})
    method=req.get('method')
    meta=p.get('_meta',{})
    ver=meta.get(PREFIX+'protocolVersion')
    if method=='initialize' and p.get('protocolVersion') in LEGACY:
        return dict(res,result=dict(protocolVersion=p['protocolVersion'],capabilities={'tools':{}},serverInfo=INFO))
    if (not legacy or ver) and ver!=VERSION:
        return dict(res,error=dict(code=-32022,message='Unsupported protocol version',data={'supported':[VERSION,*LEGACY],'requested':ver}))
    result={} if legacy else {'resultType':'complete','_meta':{PREFIX+'serverInfo':INFO}}
    if method=='server/discover':result.update(supportedVersions=[VERSION,*LEGACY],capabilities={'tools':{}})
    elif method=='tools/list':result['tools']=TOOLS
    elif method=='tools/call':
        if p.get('arguments',{})!={} or p.get('name') not in [t['name'] for t in TOOLS]:
            return dict(res,error=dict(code=-32602,message='Invalid tool or arguments'))
        out=evidence(data,p['name'])
        result.update(content=[dict(type='text',text=json.dumps(out))],structuredContent=out,isError=False)
    elif method!='ping':return dict(res,error=dict(code=-32601,message='Unknown method'))
    return dict(res,result=result)

def serve(profile):
    check(profile in ('uci','demo'),'Public only')
    data=json.loads((Path(__file__).with_name('data')/(profile+'.json')).read_text(encoding='utf8'))
    legacy=False
    while True:
        raw=sys.stdin.buffer.readline(65537)
        if not raw or len(raw)>65536:break
        try:
            req=json.loads(raw)
            if 'id' not in req:continue
            check(req.get('jsonrpc')=='2.0','RPC')
            res=respond(req,data,legacy)
            if req.get('method')=='initialize':legacy='result' in res
        except Exception:res=dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
        print(json.dumps(res),flush=True)

def tool_fingerprint(result,name):
    matches=[tool for tool in result['tools'] if tool['name']==name]
    check(len(matches)==1,'MCP aracı bulunamadı.')
    tool=matches[0]
    schema=tool.get('inputSchema') or {}
    check(tool.get('annotations',{}).get('readOnlyHint') is True
          and schema.get('type')=='object' and not schema.get('required')
          and not (set(schema)-{'type','properties','required','additionalProperties','$schema','title','description'}),
          'MCP aracı salt okunur ve parametresiz olmalı.')
    return hashlib.sha256(json.dumps(tool,sort_keys=True).encode()).hexdigest()


def snapshot_stock(result):
    check(not result.get('isError'),'MCP aracı hata döndürdü.')
    out=result.get('structuredContent') or {}
    stock=out.get('stock')
    check(type(stock)==list and len(stock)==4 and all(type(v)==int and 0<=v<10**9 for v in stock),
          'MCP yanıtında dört geçerli segment sayısı bulunamadı.')
    return {'stock':stock}


def query(command=None,name='snapshot',fingerprint=None, *, profile='demo'):
    # A local, version-pinned tool with no arguments. Never execute a command supplied by an LLM.
    check(profile in ('demo','uci'),'MCP örneği')
    args=command or [sys.executable,'-m','cmi.mcp',profile]
    check(isinstance(args,list) and args and all(isinstance(a,str) for a in args)
          and Path(args[0]).is_absolute(),'Geçersiz MCP istemci yapılandırması.')
    meta={PREFIX+'clientInfo':INFO,PREFIX+'protocolVersion':VERSION,PREFIX+'clientCapabilities':{}}
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','PATH','TEMP','TMP','WINDIR')}
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    import threading
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env) as p:
        timer=threading.Timer(10,p.kill)
        timer.start()
        modern=True
        def call(i,m,**params):
            b=json.dumps(dict(jsonrpc='2.0',id=i,method=m,params=dict(_meta=meta,**params) if modern else params))
            p.stdin.write(b.encode()+b'\n')
            p.stdin.flush()
            for _ in range(10):
                raw=p.stdout.readline(65537)
                check(0<len(raw)<=65536,'MCP sınırı')
                d=json.loads(raw)
                check(d.get('jsonrpc')=='2.0','MCP mesajı')
                if 'id' not in d and d.get('method','').startswith('notifications/'):continue
                check(d.get('id')==i,'MCP istek numarası')
                if m=='server/discover' and d.get('error',{}).get('code') in (-32601,-32022):return None
                check('result' in d and 'error' not in d,'MCP yanıtı')
                return d['result']
            raise ValueError('MCP bildirim sınırı')
        try:
            info=call(1,'server/discover')
            if info is None:
                modern=False
                init=call(4,'initialize',protocolVersion=LEGACY[0],clientInfo=INFO,capabilities={})
                check(init['protocolVersion'] in LEGACY and 'tools' in init['capabilities'],'MCP sürümü')
                p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
                p.stdin.flush()
            else:check(VERSION in info['supportedVersions'] and 'tools' in info['capabilities'],'MCP sürümü')
            digest=tool_fingerprint(call(2,'tools/list'),name)
            pinned=fingerprint or tool_fingerprint({'tools':[TOOLS[0]]},name)
            check(digest==pinned,'MCP araç şeması değişti. Bağlantıyı yeniden sınayın.')
            return snapshot_stock(call(3,'tools/call',name=name,arguments={}))
        finally:
            p.kill()
            timer.cancel()
def main():serve(sys.argv[1] if len(sys.argv)>1 else 'demo')
if __name__=='__main__':main()
