"""Local same-origin app. Each launch gets a single-use entry secret."""
from pathlib import Path
from typing import Literal
import json,os,sys,secrets,threading,tempfile,webbrowser,socket,time,subprocess,re
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response,JSONResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,ConfigDict,Field
from .workspace import Workspace,uid
from .analytics import D
from .ingest import check, PublicError
from .import_mapping import Mapping, inspect as inspect_columns
from .assistant import answer,design,MODELS,local_tool
from .export import package
from .reporting import SECTIONS, snapshot, brief_prompt, read_brief, excel
from .integrations import Integration
from .updates import Updater, REPOSITORY
from . import __version__
from .assistant import codex_explanation,intent,private
from .insights import describe
from .ai_settings import Session, CatalogRequest, Connection, inspect_connection, api_explanation, provider_catalog, api_chart, report_text

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
class Plan(Strict):
    kind:Literal['switch','analyze','view']
    target:str=''
    active:int=Field(default=45,ge=32,le=59)
    percentile:int|None=Field(default=None,ge=60,le=90)
    top_percent:Literal[5,10,15,20]|None=None
    date:str=''
    view:Literal['flow','matrix','cohort','models','report']='flow'
    selected:str=Field(default='',pattern='^([HACD]{2})?$')
    percent:bool=False
    chart:bool=True
    details:bool=True
    explanation:bool=True
    channel:Literal['manual','assistant']='manual'
class Approval(Strict):
    id:str
    fingerprint:str
class Context(Strict):
    view:Literal['flow','matrix','cohort','models','sources','report']
    selected:str=Field(default='',pattern='^([HACD]{2})?$')
    first:str=Field(default='',max_length=10)
    offset:int=Field(default=1,ge=1,le=12)
    task:Literal['migration','inactivity']='inactivity'
    period:str=Field(default='',max_length=10)
    band:int|None=Field(default=None,ge=0,le=4)
class ClearChat(Strict):
    conversation:str=Field(pattern='^[a-f0-9]{32}$')
class ForgetKey(Strict):
    provider:Literal['go','openai']
class Language(Strict):
    language:Literal['en','tr']
class Question(Strict):
    language:Literal['en','tr']='tr'
    conversation:str=Field(default='',pattern='^[a-f0-9]{32}$')
    go:bool=False
    context:Context|None=None
    codex:bool=False
    openai:bool=False
    api_consent:bool=False
    ai_revision:int|None=None
    local_model:bool=False
    text:str=Field(min_length=1,max_length=300)
    run:str
    date:str
class Install(Strict):
    token:str=Field(min_length=16,max_length=64,pattern='^[A-Za-z0-9_-]+$')
class Revert(Strict):
    target:str=Field(max_length=24)
class Report(Strict):
    run:str=Field(max_length=32)
    mode:Literal['month','range','all']='month'
    start:str|None=Field(default=None,pattern=r'^\d{4}-\d{2}-\d{2}$')
    date:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    language:Literal['en','tr']='en'
    revision:int=Field(ge=0)
    consent:bool=False
class Designer(Strict):
    provider:Literal['codex','gemini','deepseek','ember','go','openai']
    ai_revision:int|None=None
    topic:Literal['migration','cohorts','model evaluation']
    resume:bool=False
    cached_only:bool=False
    consent:bool=False
    run:str

def create(root,origin,secret):
    ws=Workspace(root)
    updates=Updater()
    api=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    entry=[secret]
    auth=secrets.token_urlsafe()
    folder=Path(__file__).with_name('static')
    sessions={}
    suggestions={}
    reports={}
    live=threading.Lock()
    job_lock=threading.Lock()
    integration_lock=threading.Lock()
    ai=Session(root)

    def sensitive(text):
        return private(text) or ai.contains_credential(text) or ws.integrations.contains_credential(text)

    def safe_error(ex):
        if isinstance(ex,PublicError):
            msg=str(ex)
            if len(msg)<112 and not any(c in msg for c in "'/\\") and not sensitive(msg):
                return msg
        return 'İşlem reddedildi. Kapsam, şema ve yetkileri inceleyin.'

    @api.exception_handler(RequestValidationError)
    async def invalid(request,exc):
        return JSONResponse({'detail':'Parametreleri veya erişimi kontrol edin.'},422)

    @api.middleware('http')
    async def safe(req:Request,call_next):
        if req.headers.get('host')!=origin.split('//')[1] or req.headers.get('origin',origin)!=origin:
            return Response(status_code=403)
        if req.method!='GET' and (req.headers.get('origin')!=origin or req.headers.get('x-cmi')!='1'):
            return Response(status_code=403)
        if req.url.path.startswith('/api/') and not secrets.compare_digest(req.cookies.get('cmi',''),auth):
            return Response(status_code=401)
        if req.method=='POST':
            n=req.headers.get('content-length','')
            if not n.isdigit() or int(n)>(12000000 if req.url.path in ('/api/stage','/api/import/columns') else 4096):
                return Response(status_code=413)
        try:res=await call_next(req)
        except Exception as ex:
            res=JSONResponse({'detail':safe_error(ex)},400)
        res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
            'Content-Security-Policy':"default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"})
        return res
    @api.get('/')
    def index():
        page=(folder/'index.html').read_text(encoding='utf8')
        try:
            if (root/'language').read_bytes()==b'tr':
                page=page.replace('lang="en"','lang="tr"',1)
        except OSError:pass
        return Response(page,media_type='text/html')

    @api.post('/api/language')
    def language(x:Language):
        (root/'language').write_bytes(x.language.encode('ascii'))
        return x

    @api.post('/api/models/{provider}')
    def catalog(provider:Literal['codex','go','openai','local','gemini'],spec:CatalogRequest):
        check(live.acquire(False),'Devam eden model isteğini bekleyin.')
        try:
            return provider_catalog(provider,spec,ai)
        except PublicError:
            raise
        except Exception:
            raise PublicError('Model listesi alınamadı. Kimliği elle girebilirsiniz.') from None
        finally:live.release()

    @api.post('/unlock')
    async def unlock(r:Request):
        k=(await r.body()).decode()
        if not entry or not secrets.compare_digest(k,entry[0]):raise HTTPException(401)
        entry.clear()
        res=Response(status_code=204)
        res.set_cookie('cmi',auth,httponly=True,samesite='strict',path='/api')
        return res
    @api.get('/api/state')
    def current():
        state=ws.current()
        run=state['run']
        integrations=ws.integrations.public()
        return dict(**state,updates=updates.status(),integrations=integrations,
                    about=dict(version=__version__,license='Apache-2.0',author='canyrtcn',
                               author_url='https://github.com/canyrtcn',
                               repo_url='https://github.com/'+REPOSITORY,
                               license_url='https://github.com/'+REPOSITORY+'/blob/main/LICENSE'),
                    resumable=[p for (r,p),sid in list(sessions.items()) if r==run and sid],
                    cached=[p+'/'+t for r,p,t in list(suggestions) if r==run],
                    connections=[kind for kind,mode in integrations['sources'].items() if mode!='off'],
                    live=ai.left,ai=ai.public(),local_model=ai.model,providers=MODELS,external=integrations['mcp'] in ('operator','http'))

    @api.post('/api/ai/forget')
    def forget(x:ForgetKey):
        check(live.acquire(False),'Devam eden model isteğini bekleyin.')
        try:
            ai.forget(x.provider)
            sessions.clear()
            suggestions.clear()
            return dict(ai=ai.public(),live=ai.left,local_model=ai.model)
        finally:live.release()

    @api.post('/api/ai/{operation}')
    async def connection(operation:Literal['check','configure'],request:Request):
        # Parse here so validation errors never echo a submitted credential.
        from starlette.concurrency import run_in_threadpool
        try:
            spec=Connection.model_validate_json(await request.body())
        except ValueError:
            return JSONResponse({'detail':'Bağlantı alanlarını ve sınırları kontrol edin.'},422)
        check(live.acquire(False),'Devam eden model isteğini bekleyin.')
        try:
            spec.validate_fields(ai)
            if spec.provider in ('openai','go'):
                check(ai.ceiling != 0,'Dış istekler başlatma ayarıyla kapalı.')
            if operation=='check':
                return dict(message=await run_in_threadpool(inspect_connection,spec))
            await run_in_threadpool(ai.apply,spec)
            sessions.clear()
            suggestions.clear()
            return dict(ai=ai.public(),live=ai.left,local_model=ai.model)
        finally:live.release()

    def update_action(name,action):
        run=ws.current()['run']
        try:
            result=action()
            ws.audit('update-'+name,run,result.get('target') or result.get('version') or 'none')
            return result
        except Exception as ex:
            ws.audit('update-failed',run,name+' / '+type(ex).__name__)
            raise
    @api.post('/api/updates/check')
    def inspect_release():
        return update_action('check',updates.inspect)
    @api.post('/api/updates/install')
    def install(x:Install):
        return update_action('install',lambda:updates.install(x.token))
    @api.post('/api/updates/rollback')
    def revert(x:Revert):
        return update_action('rollback',lambda:updates.rollback(x.target))
    @api.post('/api/plan')
    def plan(x:Plan):return ws.plan(x.model_dump())
    @api.post('/api/import/columns')
    async def columns(r:Request,source:Literal['csv','xlsx'],sheet:int=0,delimiter:Literal[',',';']=',',detect:bool=True):
        from starlette.concurrency import run_in_threadpool
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            path=Path(tmp)/('input.'+source)
            path.write_bytes(await r.body())
            try:
                return await run_in_threadpool(inspect_columns,path,delimiter,sheet,detect)
            except PublicError:
                raise
            except Exception:
                raise PublicError('Dosya başlıkları okunamadı.') from None

    @api.post('/api/stage')
    async def stage(r:Request,source:Literal['csv','xlsx','sqlite','rest'],start:D,end:D,
                    gap_start:D|None=None,gap_end:D|None=None,dedup:bool=False,delimiter:Literal[',',';']=',',dmy:bool=False):
        from starlette.concurrency import run_in_threadpool
        check(bool(gap_start)==bool(gap_end),'Eksik tarih')
        gaps=[(gap_start,gap_end)] if gap_start else []
        raw_mapping=r.headers.get('x-cmi-mapping')
        mapping=None
        if raw_mapping:
            check(source in ('csv','xlsx') and len(raw_mapping)<=1024,'Sütun eşleştirmesini kontrol edin.')
            try:
                mapping=Mapping.model_validate_json(raw_mapping)
            except ValueError:
                raise PublicError('Sütun eşleştirmesini kontrol edin.') from None
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            path=Path(tmp)/('input.'+source)
            if source in ('csv','xlsx'):
                path.write_bytes(await r.body())
            return await run_in_threadpool(ws.stage,source,start,end,path,gaps,dedup,delimiter,dmy,mapping)
    @api.post('/api/dismiss/{key}')
    def close(key:str): ws.dismiss(key)
    @api.post('/api/confirm')
    def confirm(x:Approval):
        job=uid()
        stop=threading.Event()
        def task():
            try:
                target=ws.execute(x.id,x.fingerprint,stop)
                ws.jobs[job]=('done',target,None)
            except Exception as ex:
                ws.jobs[job]=('failed',safe_error(ex),None)
        with job_lock:
            check(not any(v[0]=='running' for v in list(ws.jobs.values())),'Devam eden iş var')
            if len(ws.jobs)>=80:ws.jobs.pop(next(iter(ws.jobs)))
            ws.jobs[job]=('running',None,stop)
        threading.Thread(target=task,daemon=True).start()
        return job
    @api.get('/api/jobs/{key}')
    def status(key:str):return ws.jobs[key][:2]
    @api.post('/api/stop/{key}')
    def cancel(key:str):
        if ws.jobs[key][2]:ws.jobs[key][2].set()
    @api.post('/api/chat/clear')
    def clear_chat(x:ClearChat):
        check(live.acquire(False),'Devam eden model isteğini bekleyin.')
        try:
            for key in list(ai.threads):
                if key[0]==x.conversation:del ai.threads[key]
            return Response(status_code=204)
        finally:live.release()

    @api.post('/api/ask')
    def ask(x:Question):
        s=ws.current()
        check(x.run==s['run'],'Eski sürüm')
        check(sum([x.local_model,x.codex,x.openai,x.go])<=1,'Tek bir model seçin')
        check(not sensitive(x.text),'Dosya yolu, anahtar veya özel bilgi yazmayın.')
        if x.codex or x.openai or x.go or x.local_model:
            check(x.api_consent and x.ai_revision==ai.revision,'Model isteği için güncel ayar ve onay gerekli.')
        def check_revision():
            check(x.ai_revision in (None,ai.revision),'AI ayarları değişti. Sayfayı yenileyin.')
        check_revision()
        classify=x.local_model and intent(x.text)=='clarify'
        result=describe(s['data'],x.text,x.date,x.run,x.context,x.codex or x.openai or x.go or classify,language=x.language) if x.context else None
        if result and result['action']=='clarify':
            result['router']='scope'
            return result
        if x.codex or x.openai or x.go:
            check(intent(x.text)!='denied','Bu istek izin dışı. Kişisel veri veya komut göndermeyin.')
            check(result and x.run in ('demo','uci'),'Dış yorum yalnız hazır demo ve UCI analizlerinde açık.')
            provider='go' if x.go else 'openai' if x.openai else 'codex'
            check(live.acquire(False),'Bekleyin')
            try:
                check_revision()
                if x.openai or x.go:
                    check(ai.api and ai.provider==provider,'API ayarını ve ücret onayını kontrol edin.')
                else:
                    check(ai.api is None and (ai.provider=='codex' or ai.revision==0),'ChatGPT bağlantısını AI Ayarları bölümünden etkinleştirin.')
                ai.charge()
                ws.audit('provider',x.run,provider+' / explain')
                try:
                    args=(x.text,result['facts'],result['focus'])
                    thread=(x.conversation,x.run,x.date,x.context.model_dump_json(),x.language,provider)
                    sid,history=ai.threads.get(thread,(secrets.token_hex(16),[]))
                    if x.conversation and thread not in ai.threads:
                        if len(ai.threads)>=24:
                            ai.threads.pop(next(iter(ai.threads)))
                        ai.threads[thread]=(sid,history)
                    context=dict(language=x.language,history=history,scope=result['evidence'])
                    if x.codex:
                        focus,comment=codex_explanation(*args,**ai.codex,**context)
                    else:
                        protocol=ai.go_route() if x.go else None
                        disable_thinking=bool(x.go and protocol=='messages' and ai.go_toggle)
                        effort=(None if disable_thinking else ai.go_effort) if x.go else None
                        focus,comment=api_explanation(ai.api,*args,session=sid,protocol=protocol,
                                                      effort=effort,disable_thinking=disable_thinking,**context)
                    check(not sensitive(comment),'Model yorumu denetimi geçemedi')
                    check(ws.current()['run']==x.run,'Sürüm değişti')
                    result['comment']=comment
                    if x.conversation:
                        turn=dict(question=x.text,fact=focus,comment=comment)
                        ai.threads[thread]=(sid,(history+[turn])[-3:])
                    result.update(router=provider,live=ai.left,used=ai.used)
                    result['message']=result['facts'][focus]
                    result['focus']=focus
                except Exception as ex:
                    ws.audit('provider-failed',x.run,provider+' / '+type(ex).__name__)
                    if isinstance(ex,ValueError) and str(ex) in ('Model yorumu denetimi geçemedi','Geçersiz kanıt'):
                        result.update(router='evidence',live=ai.left,used=ai.used)
                        result['warning']=('The model supplied no supported commentary. The calculated result is below.'
                                           if x.language=='en' else
                                           'Modelden doğrulanabilir yorum gelmedi. Aşağıda CMI’nin hesapladığı bulgu var.')
                    elif isinstance(ex,subprocess.TimeoutExpired):
                        raise PublicError('Codex zaman aşımına uğradı. İstek tekrarlanmadı.') from None
                    else:
                        raise
                check(ws.current()['run']==x.run,'Sürüm değişti')
            finally:live.release()
        if result and x.local_model:
            check(live.acquire(False),'Devam eden model isteğini bekleyin.')
            try:
                check_revision()
                check(ai.port and ai.model,'Yerel model hazır değil.')
                ws.audit('loopback',x.run,'explain')
                key=local_tool(x.text,ai.port,ai.model,explain=True)
                check(ws.current()['run']==x.run,'Sürüm değişti')
                if key in result['facts']:
                    result['focus']=key
                    result['message']=result['facts'][key]
                    result['router']='local'
                elif classify:
                    return dict(action='clarify',router='local',message='No relevant evidence in the selected analysis.'
                                  if x.language=='en' else 'Bu soru için seçili analizde uygun bir bulgu bulunamadı.')
            finally:live.release()
        if result:
            result.pop('facts')
            ws.audit('explain',x.run,x.context.view+' / '+result['focus'])
            return result
        proposal=None
        if x.local_model:
            check(live.acquire(False),'Devam eden model isteğini bekleyin.')
            try:
                check_revision()
                check(ai.port and ai.model,'Yerel model hazır değil.')
                ws.audit('loopback',x.run,'propose')
                proposal=local_tool(x.text,ai.port,ai.model)
            finally:live.release()
        a=answer(s['data'],x.text,x.date,x.run,proposal)
        if x.language=='en':
            from .english import command
            a['message']=command(a,s['data'],x.date)
        ws.audit('local',x.run,a['action'])
        return a
    @api.post('/api/report/{operation}')
    def report(operation:Literal['view','generate','export'],x:Report):
        current=ws.current()
        check(x.run==current['run'],'Sürüm değişti')
        evidence=snapshot(current['data'],x.run,x.date,x.language,mode=x.mode,start=x.start)
        check(x.revision==ai.revision,'AI ayarları değişti. Sayfayı yenileyin.')
        key=(x.run,current['rev'],x.mode,x.start,x.date,x.language,ai.revision)
        narrative=reports.get(key)
        if operation=='generate':
            check(x.consent and ai.provider in ('go','openai','codex','local'),'Rapor için model bağlantısı ve onay gerekli.')
            check(x.run in ('demo','uci') or ai.provider=='local','Özel veri raporları için yerel model kullanın.')
            check(evidence['metrics']['customers'] is not None,'Bu kesitte rapor için yeterli veri yok.')
            check(live.acquire(False),'Devam eden model isteğini bekleyin.')
            try:
                check(x.revision==ai.revision,'AI ayarları değişti. Sayfayı yenileyin.')
                if ai.provider!='local':
                    ai.charge()
                instructions,task=brief_prompt(evidence)
                ws.audit('report',x.run,ai.provider)
                reply=report_text(ai,instructions,task,secrets.token_hex(16))
                sections=read_brief(reply.text,task,partial=reply.partial,
                                    secret=ai.api.key.get_secret_value() if ai.api else '')
                check(not any(sensitive(text) for text in sections.values()),'Model raporu denetimi geçemedi.')
                if reply.partial:
                    ws.audit('report-partial',x.run,ai.provider)
                actual=ws.current()
                check(actual['run']==x.run and actual['rev']==current['rev'],'Sürüm değişti')
                narrative=dict(sections=sections,partial=reply.partial,
                               missing=[name for name in SECTIONS if name not in sections],
                               provider=ai.provider,model=ai.api.model if ai.api else
                               ai.codex.get('model') if ai.provider=='codex' else ai.model)
                if key not in reports and len(reports)>=12:
                    reports.pop(next(iter(reports)))
                reports[key]=narrative
            except subprocess.TimeoutExpired:
                raise PublicError('Model raporu zaman aşımına uğradı.') from None
            finally:live.release()
        if operation=='export':
            body=excel(evidence,narrative['sections'] if narrative else None,
                       narrative['provider'] if narrative else None,
                       partial=bool(narrative and (narrative['partial'] or narrative['missing'])))
            return Response(body,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            headers={'Content-Disposition':f'attachment; filename="CMI-report-{evidence["scope"]["start"]}-{x.date}.xlsx"'})
        return dict(**evidence,narrative=narrative,live=ai.left,used=ai.used)

    @api.post('/api/chart')
    def suggest(x:Designer):
        check(live.acquire(False),'Bekleyin')
        try:
            current=ws.current()
            run=current['run']
            check(x.run==run,'Sürüm değişti')
            check(current['data']['source'] in ('demo','uci'),'Özel veri alanında dış çağrı kapalı')
            check(x.ai_revision in (None,ai.revision),'AI ayarları değişti. Sayfayı yenileyin.')
            if x.provider in ('go','openai'):
                check(ai.provider==x.provider and x.ai_revision==ai.revision,'Grafik için etkin bir API bağlantısı gerekli.')
            key=(run,x.provider,x.topic)
            if key in suggestions and not x.resume:
                ws.audit('cache',run,x.provider)
                return dict(**suggestions[key],cached=True)
            check(not x.cached_only,'Önbellek artık geçerli değil')
            check(x.consent and x.ai_revision==ai.revision,'Model isteği için güncel ayar ve onay gerekli.')
            check(ai.left!=0,'Dış çağrı kapalı')
            old=sessions.get((run,x.provider)) if x.resume else None
            if x.resume:check(x.provider in ('deepseek','ember') and old,'Uygun oturum yok')
            ai.charge()
            ws.audit('provider',run,x.provider)
            t=time.monotonic()
            try:
                if x.provider in ('go','openai'):
                    origin=ai.go_route() if x.provider=='go' else None
                    disable_thinking=bool(x.provider=='go' and origin=='messages' and ai.go_toggle)
                    effort=(None if disable_thinking else ai.go_effort) if x.provider=='go' else None
                    answer=api_chart(ai.api,x.topic,session=secrets.token_hex(16),protocol=origin,
                                     effort=effort,disable_thinking=disable_thinking)
                    sid=None
                elif x.provider=='gemini':
                    answer,sid=design(x.provider,x.topic,old,model=ai.chart_model)
                elif x.provider=='codex':
                    answer,sid=design(x.provider,x.topic,old,**ai.codex)
                else:
                    answer,sid=design(x.provider,x.topic,old)
            except Exception as ex:
                ws.audit('provider-failed',run,x.provider+' / '+type(ex).__name__)
                raise
            check(ws.current()['run']==run,'Sürüm değişti')
            sessions[(run,x.provider)]=sid
            elapsed=round((time.monotonic()-t)*1000)
            ws.audit('provider-ok',run,f'{x.provider} / {elapsed} ms / cost ?')
            suggestions[key]=dict(view=answer,session=bool(sid))
            return dict(**suggestions[key],cached=False)
        finally:live.release()
    @api.post('/api/integrations/{operation}')
    def integration(operation:Literal['check','save','disconnect'],spec:Integration):
        check(integration_lock.acquire(False),'Bağlantı işlemi sürüyor.')
        try:
            if operation=='disconnect':
                ws.integrations.disconnect(spec.kind)
                detail={}
            elif operation=='check':
                detail=ws.integrations.probe(spec)
            else:
                detail=ws.integrations.save(spec)
            ws.audit('integration-'+operation,ws.current()['run'],spec.kind)
            info=ws.integrations.public()
            return dict(info=info,detail=detail,connections=[k for k,v in info['sources'].items() if v!='off'])
        finally:integration_lock.release()

    @api.post('/api/mcp')
    def mcp():
        check(integration_lock.acquire(False),'Bağlantı işlemi sürüyor.')
        try:
            ws.audit('mcp',ws.current()['run'],ws.integrations.public()['mcp'])
            return ws.integrations.snapshot()
        finally:integration_lock.release()
    @api.post('/api/export/{run}')
    def export(run:str):
        s=ws.current()
        check(s['run']==run,'Sürüm değişti')
        data=package(run,s['data'])
        ws.audit('export',run,'BI')
        return Response(data,media_type='application/zip')
    if (folder/'assets').exists():api.mount('/assets',StaticFiles(directory=folder/'assets'))
    return api

def main():
    import uvicorn
    root=Path(os.getenv('CMI_HOME',Path.home()/'.cmi')).resolve()
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    origin='http://127.0.0.1:'+str(sock.getsockname()[1])
    secret=secrets.token_urlsafe()
    url=origin+'/#'+secret
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    lease=(root/'server.lock').open('a+b')
    try:
        if os.name=='nt':
            import msvcrt
            lease.seek(0)
            msvcrt.locking(lease.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:raise SystemExit('CMI bu çalışma alanında zaten açık.')
    app=create(root,origin,secret)
    class LocalServer(uvicorn.Server):
        async def startup(self,sockets=None):
            await super().startup(sockets=sockets)
            if not self.started:return
            if '--no-browser' in sys.argv:print(url,flush=True)
            else:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    server=LocalServer(uvicorn.Config(app,access_log=False,log_level='warning'))
    if '--watch-stdin' in sys.argv:
        def watch():
            if os.name=='nt':
                # A synchronous read on the parent pipe can block DLL loading on Windows.
                # Poll without holding the pipe open in a blocking read.
                fd=sys.stdin.fileno()
                os.set_blocking(fd,False)
                while True:
                    try:
                        os.read(fd,1)
                        break
                    except BlockingIOError:
                        time.sleep(.15)
                    except BrokenPipeError:
                        break
            else:
                sys.stdin.buffer.read(1)
            server.should_exit=True
        threading.Thread(target=watch,daemon=True).start()
    try:server.run(sockets=[sock])
    finally:lease.close()
if __name__=='__main__':main()
