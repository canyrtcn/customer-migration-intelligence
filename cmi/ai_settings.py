"""Per-process assistant connections. Private keys never enter the workspace or client state."""
import json
import os
import re
import subprocess
import tempfile
import threading
from typing import Literal, NamedTuple

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .assistant import (check_codex_login, codex_environment, codex_request, exe,
                        explanation_prompt, validate_explanation, valid_model, EFFORTS)
from .ingest import check, PublicError
from .credentials import CredentialStore
from . import __version__

API = 'https://api.openai.com/v1'
GO = 'https://opencode.ai/inference/go'
REMOTE=('codex','openai','go')
GO_RESPONSES=GO+'/openai/v1/responses'
GO_COMPLETIONS=GO+'/openai/v1/chat/completions'
GO_MESSAGES=GO+'/anthropic/v1/messages'
GO_MODELS=GO+'/v1/models'


def codex_models():
    """Read model metadata over stdio. No thread or inference request is created."""
    requests=[dict(method='initialize',id=1,params=dict(clientInfo=dict(name='cmi',version=__version__))),
              dict(method='initialized'),dict(method='model/list',id=2,params={'limit':100})]
    with tempfile.TemporaryDirectory() as wd:
        client,env=exe('codex'),codex_environment(wd)
        check_codex_login(client,wd,env)
        with subprocess.Popen([client,'app-server','--stdio'],cwd=wd,env=env,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8') as proc:
            timer=threading.Timer(8,proc.stdin.close)
            timer.start()
            try:
                proc.stdin.write(''.join(json.dumps(r)+'\n' for r in requests))
                proc.stdin.flush()
                for line in proc.stdout:
                    event=json.loads(line)
                    if event.get('id')==2:
                        models=[dict(id=m['model'],efforts=[e['reasoningEffort'] for e in m['supportedReasoningEfforts']
                                     if e['reasoningEffort'] in EFFORTS])
                                for m in event['result']['data'] if valid_model(m['model'])]
                        if models:return models
                        break
            finally:
                timer.cancel()
                proc.stdin.close()
                try:proc.wait(timeout=2)
                except subprocess.TimeoutExpired:proc.kill()
    raise PublicError('Model listesi alınamadı. Kimliği elle girebilirsiniz.')


def local_models_url(port):
    return f'http://127.0.0.1:{port}/v1/models'


class CatalogRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    key: SecretStr | None = None
    reuse_revision: int | None = Field(default=None,ge=0)
    port: int | None = Field(default=None,ge=1024,le=65535)

    def resolve_key(self, provider, session):
        if self.reuse_revision is not None:
            saved=session.saved.get(provider)
            current=session.api if session.provider==provider else None
            check(provider in ('openai','go') and self.key is None and (current or saved)
                  and self.reuse_revision==session.revision,
                  'Oturum değişti. API anahtarını yeniden girin.')
            return (current or saved).key
        if provider=='openai':
            check(self.key and re.fullmatch(r'sk-[a-zA-Z0-9_-]{12,480}',self.key.get_secret_value()),
                  'OpenAI API anahtarını kontrol edin.')
        elif provider=='go':
            check(self.key is None or re.fullmatch(r'[A-Za-z0-9._~-]{12,480}',self.key.get_secret_value()),
                  'OpenCode Go API anahtarını kontrol edin.')
        else:
            check(self.key is None,'Bu bağlantıda API anahtarı kullanılmaz.')
        return self.key


class Connection(CatalogRequest):
    provider: Literal['codex','openai','go','local','rules']
    model: str = Field(default='',max_length=96)
    limit: int | None = Field(default=None,ge=1,le=9007199254740991)
    effort: str = ''
    chart: Literal['codex','gemini','deepseek','ember','go','openai'] | None = None
    chart_model: str = Field(default='',max_length=96)
    remember: bool = False

    def validate_fields(self,session):
        if self.provider=='go':
            self.model=self.model.removeprefix('opencode-go/')
        self.key=self.resolve_key(self.provider,session)
        check(not self.effort or self.provider=='codex' and self.effort in EFFORTS,'Geçersiz akıl yürütme düzeyi.')
        check(self.chart not in ('go','openai') or self.provider==self.chart,'Grafik için etkin bir API bağlantısı gerekli.')
        check(not self.chart_model or self.chart=='gemini' and valid_model(self.chart_model),
              'Grafik modeli kimliğini kontrol edin.')
        if self.provider=='rules':
            check(not self.model,'Model kimliğini kontrol edin.')
        elif self.provider!='codex' or self.model:
            check(valid_model(self.model,self.provider=='local'),'Model kimliğini kontrol edin.')
        if self.provider=='go':
            check(self.key and re.fullmatch(r'[A-Za-z0-9._~-]{12,480}',self.key.get_secret_value())
                  and self.key.get_secret_value()!=self.model,'OpenCode Go API anahtarını kontrol edin.')
        elif self.provider=='openai':
            check('/' not in self.model and self.key and
                  re.fullmatch(r'sk-[a-zA-Z0-9_-]{12,480}',self.key.get_secret_value()),
                  'OpenAI model kimliğini ve API anahtarı biçimini kontrol edin.')
        else:
            check(self.key is None,'Bu bağlantıda API anahtarı kullanılmaz.')
        check((self.provider=='local') == (self.port is not None),'Yerel model portunu kontrol edin.')


def request_json(url, *, key=None, body=None, transport=None, session=None, timeout=None):
    """Fixed destinations only, no redirects, proxy environment, raw errors or retries."""
    if key:
        check(url in {API+'/responses',API+'/models',GO+'/v1/usage',GO_MODELS,GO_RESPONSES,GO_COMPLETIONS,GO_MESSAGES}
              or (url.startswith(API+'/models/') and valid_model(url.removeprefix(API+'/models/'))),
              'Geçersiz API adresi.')
    else:
        check((url==GO_MODELS and body is None)
              or (body is None and re.fullmatch(r'http://127\.0\.0\.1:\d+/v1/models',url))
              or (body is not None and re.fullmatch(r'http://127\.0\.0\.1:\d+/v1/chat/completions',url)),
              'Geçersiz yerel adres.')
    headers={'Authorization':'Bearer '+key.get_secret_value()} if key else {}
    if url.startswith(GO+'/'):
        headers['User-Agent']='CustomerMigrationIntelligence/'+__version__
        if session:headers['x-opencode-session']=session
        if url==GO_MESSAGES:headers['anthropic-version']='2023-06-01'
    limit = timeout if timeout is not None else (45 if body is not None else 12)
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, transport=transport,
                          timeout=httpx.Timeout(limit, connect=min(10, limit))) as client:
            with client.stream('POST' if body is not None else 'GET',url,headers=headers,json=body) as response:
                errors={401:'API anahtarı reddedildi.',403:'Sağlayıcı erişimi reddetti. Abonelik, bölge ve model izinlerini kontrol edin.',
                        404:'Model bulunamadı. Model kimliğini kontrol edin.',
                        429:'İstek sınırı veya API bakiyesi yetersiz.',
                        400:'Model bu yanıt biçimini kabul etmedi.'}
                check(response.status_code==200,errors.get(response.status_code,'Bağlantı başarısız. Sunucuyu kontrol edin.'))
                raw=bytearray()
                for block in response.iter_bytes(8192):
                    raw.extend(block)
                    check(len(raw)<=1048576,'Model yanıtı çok büyük.')
        data=json.loads(raw)
        check(isinstance(data,dict),'Beklenmeyen model yanıtı.')
        return data
    except httpx.TimeoutException:
        raise PublicError('Bağlantı zaman aşımına uğradı. Otomatik tekrar yapılmadı.') from None
    except (httpx.HTTPError,OSError,json.JSONDecodeError,UnicodeError):
        raise PublicError('Model sunucusuna ulaşılamadı veya geçersiz yanıt alındı.') from None


def listed_models(result, *, local=False):
    return sorted({item['id'] for item in result.get('data',[])
                   if isinstance(item,dict) and isinstance(item.get('id'),str)
                   and valid_model(item['id'],local)}, key=str.casefold)


def preferred_effort(efforts):
    for level in ('none','minimal','low','medium','high'):
        if level in efforts:
            return level
    return None


def go_catalog():
    models=[]
    for info in request_json(GO_MODELS).get('data',[]):
        if not isinstance(info,dict):
            continue
        model=info.get('id')
        if not isinstance(model,str) or not valid_model(model) or info.get('type')!='chat':
            continue
        if 'text' not in (info.get('modalities') or {}).get('output',[]):
            continue
        protocol=info.get('recommended_api')
        if protocol not in ('responses','messages','chat-completions','interactions','generate-content'):
            continue
        name=info.get('name','')
        # Only model names and fixed protocol tags enter UI state.
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9 +.,_()/:-]{1,96}",name):
            name=model
        reasoning=(info.get('capabilities') or {}).get('reasoning') or {}
        efforts=reasoning.get('effort') or []
        effort=preferred_effort(efforts)
        out_limit=(info.get('limit') or {}).get('output')
        out_limit=out_limit if isinstance(out_limit,int) and out_limit>0 else None
        models.append(dict(id=model,name=name,protocol=protocol,effort=effort,
                           low_effort=effort in ('none','minimal','low'),
                           toggle=bool(reasoning.get('toggle')),output_limit=out_limit))
    check(models,'Sağlayıcının metin modeli listesi boş.')
    return sorted({m['id']:m for m in models}.values(),key=lambda info:info['name'].casefold())


def gemini_models():
    # The CLI may retain its working directory through a shared language server on Windows.
    wd=tempfile.gettempdir()
    result=subprocess.run([exe('agy'),'models'],cwd=wd,env=codex_environment(wd),input='',
                          capture_output=True,text=True,encoding='utf8',errors='replace',timeout=12)
    check(result.returncode==0,'Antigravity model listesi alınamadı. İstemci oturumunu kontrol edin.')
    models=[]
    for line in result.stdout.splitlines():
        model,sep,name=line.strip().partition('\t')
        if sep and valid_model(model):
            models.append(dict(id=model,name=name if re.fullmatch(r"[A-Za-z0-9 +.,_()/:-]{1,96}",name) else model))
    check(models,'Sağlayıcının metin modeli listesi boş.')
    return models


def provider_catalog(provider, spec, session):
    if provider=='codex':
        return codex_models()
    if provider=='gemini':
        return gemini_models()
    if provider=='go':
        return go_catalog()
    key=spec.resolve_key(provider,session)
    if provider=='openai':
        result=request_json(API+'/models',key=key)
        excluded=('embed','moderation','tts','transcrib','whisper','dall-e','image','realtime','audio','sora','search-preview')
        ids=[m for m in listed_models(result) if not any(part in m.lower() for part in excluded)]
    else:
        check(spec.port is not None,'Yerel model portunu kontrol edin.')
        ids=listed_models(request_json(local_models_url(spec.port)),local=True)
    check(ids,'Sağlayıcının metin modeli listesi boş.')
    return [dict(id=m) for m in ids]


def inspect_connection(spec):
    if spec.provider=='codex':
        try:
            with tempfile.TemporaryDirectory() as wd:
                check_codex_login(exe('codex'),wd,codex_environment(wd))
        except (OSError,subprocess.TimeoutExpired):
            raise PublicError('Codex çalıştırılamadı. İstemciyi ve oturumu kontrol edin.') from None
        return 'ChatGPT oturumu açık. Model yanıtı ve hesap kotası sınanmadı.'
    if spec.provider=='go':
        check_go(spec,models=True)
        return 'Go anahtarı ve model listesi kontrol edildi. Üretim isteği yapılmadı.'
    if spec.provider=='openai':
        result=request_json(API+'/models/'+spec.model,key=spec.key)
        check(result.get('id')==spec.model,'Model kimliği eşleşmedi.')
        return 'Anahtar ve model erişimi doğrulandı. Üretim isteği yapılmadı.'
    if spec.provider=='local':
        result=request_json(local_models_url(spec.port))
        check(any(isinstance(m,dict) and m.get('id')==spec.model for m in result.get('data',[])),
              'Model, yerel sunucunun model listesinde yok.')
        return 'Model yerel listede bulundu. Araç çağrıları sınanmadı.'
    return 'Yerel açıklamalar bağlantı gerektirmez.'


def check_go(spec,models=False):
    usage=request_json(GO+'/v1/usage',key=spec.key).get('usage') or {}
    check(all(usage.get(k,{}).get('status')=='ok' and 0<=usage[k].get('percent',100)<95
              for k in ('rolling','weekly','monthly')),'Go kotası denetlenemedi veya sınıra yaklaşıldı.')
    if models:
        check(any(m['id']==spec.model for m in go_catalog()),'Model Go listesinde yok.')


class ModelOutput(NamedTuple):
    text: str
    partial: bool = False


CHAT_TOKENS = 8192
REPORT_TOKENS = 16384
HIGH_REASONING_REPORT_TOKENS = 32768
LOCAL_REPORT_TOKENS = 8192
REPORT_TIMEOUT = 150
INCOMPLETE = 'Sağlayıcı yanıtı tamamlamadı.'
OUTPUT_LIMIT = 'Model, görünür rapor yazmadan çıktı sınırına ulaştı.'


def visible_output(result, protocol):
    """Separate a usable caption from hidden reasoning and provider termination metadata."""
    check(not result.get('error'),INCOMPLETE)
    partial=False
    try:
        if protocol=='responses':
            status=result.get('status')
            partial=status=='incomplete' and (result.get('incomplete_details') or {}).get('reason')=='max_output_tokens'
            check(status=='completed' or partial,INCOMPLETE)
            output=result.get('output') or []
            check(all(i['type'] in ('reasoning','message') for i in output),'Beklenmeyen araç çağrısı.')
            parts=[p for item in output if item['type']=='message' and item.get('role','assistant')=='assistant'
                   for p in item.get('content',[])]
            check(not any(p['type']=='refusal' for p in parts),'Model bu isteğe yanıt vermedi.')
            texts=[p['text'] for p in parts if p.get('type') in ('output_text','text')]
        elif protocol=='messages':
            stop=result.get('stop_reason')
            partial=stop=='max_tokens'
            check(stop in ('end_turn','stop_sequence') or partial,INCOMPLETE)
            parts=result.get('content') or []
            check(not any(p['type'].endswith('tool_use') for p in parts),'Beklenmeyen araç çağrısı.')
            texts=[p['text'] for p in parts if p['type']=='text']
        else:
            choice=result['choices'][0]
            stop=choice.get('finish_reason','stop')
            partial=stop in ('length','max_tokens',None)
            message=choice['message']
            check(not (message.get('tool_calls') or message.get('function_call')),'Beklenmeyen araç çağrısı.')
            check(not message.get('refusal'),'Model bu isteğe yanıt vermedi.')
            check(stop=='stop' or partial,INCOMPLETE)
            content=message.get('content')
            texts=[p['text'] for p in content if p['type']=='text'] if isinstance(content,list) else [content]
        reply='\n'.join(text for text in texts if isinstance(text,str) and text.strip()).strip()
    except (KeyError,TypeError,AttributeError,IndexError):
        raise PublicError('API yanıtı analiz biçimiyle uyumlu değil.') from None
    check(reply,OUTPUT_LIMIT if partial else 'Model görünür bir metin yanıtı döndürmedi.')
    return ModelOutput(reply,partial)


def provider_output(result, protocol):
    output=visible_output(result,protocol)
    check(not output.partial,INCOMPLETE)
    return output.text


def responses_payload(url,spec,instructions,task,*,schema=None,session=None,budget=CHAT_TOKENS,effort=None,timeout=None):
    body=dict(model=spec.model,store=False,max_output_tokens=budget,instructions=instructions,input=task)
    if schema is not None:
        body['text']={'format':dict(type='json_schema',name='cmi_result',strict=True,schema=schema)}
    if effort:
        body['reasoning']={'effort':effort}
    options=dict(key=spec.key,body=body)
    if session:
        options['session']=session
    if timeout is not None:
        options['timeout']=timeout
    return request_json(url,**options)


def responses_text(url,spec,instructions,task,*,schema=None,session=None):
    return provider_output(responses_payload(url,spec,instructions,task,schema=schema,session=session),'responses')


def go_payload(spec,session,protocol,instructions,task,*,budget=CHAT_TOKENS,effort=None,disable_thinking=False,timeout=None):
    check_go(spec)
    extra={'timeout':timeout} if timeout is not None else {}
    if protocol=='responses':
        return responses_payload(GO_RESPONSES,spec,instructions,task,session=session,budget=budget,effort=effort,**extra),'responses'
    if protocol=='messages':
        body=dict(model=spec.model,max_tokens=budget,system=instructions,messages=[dict(role='user',content=task)])
        if disable_thinking:
            body['thinking']={'type':'disabled'}
        return request_json(GO_MESSAGES,key=spec.key,body=body,session=session,**extra),'messages'
    # Go also exposes its text models through the documented Chat Completions translation.
    body=dict(model=spec.model,max_tokens=budget,stream=False,messages=[
        dict(role='system',content=instructions),dict(role='user',content=task)])
    if effort:
        body['reasoning_effort']=effort
    return request_json(GO_COMPLETIONS,key=spec.key,body=body,session=session,**extra),'chat-completions'


def go_text(spec,session,protocol,instructions,task,*,effort=None,disable_thinking=False):
    return provider_output(*go_payload(spec,session,protocol,instructions,task,
                                       effort=effort,disable_thinking=disable_thinking))


def unwrap(text):
    fenced=re.fullmatch(r'\x60{3}(?:json|text|plaintext)?[ \t]*\r?\n(.*?)\r?\n[ \t]*\x60{3}',text.strip(),re.I|re.S)
    return fenced[1].strip() if fenced else text.strip()


def parse_json(text):
    try:
        return json.loads(unwrap(text))
    except json.JSONDecodeError:
        raise PublicError('API yanıtı analiz biçimiyle uyumlu değil.') from None


def api_chart(spec,topic,*,session=None,protocol=None,effort=None,disable_thinking=False):
    from .assistant import CHART_TASKS
    detail,allowed=CHART_TASKS[topic]
    choices=sorted(allowed)
    instructions='Choose a CMI dashboard chart. Return exactly one of: '+', '.join(choices)+'. No tools.'
    if spec.provider=='go':
        reply=go_text(spec,session,protocol,instructions,detail,effort=effort,disable_thinking=disable_thinking)
        view=unwrap(reply).strip('`"').strip().lower()
        if view not in allowed:
            result=parse_json(reply)
            view=result.get('view') if isinstance(result,dict) else result
    else:
        schema=dict(type='object',additionalProperties=False,required=['view'],
                    properties=dict(view=dict(type='string',enum=choices)))
        result=parse_json(responses_text(API+'/responses',spec,instructions,detail,schema=schema))
        view=result.get('view') if isinstance(result,dict) else None
    check(isinstance(view,str) and view in allowed,'Grafik seçilen konuya uygun değil')
    return view


def api_explanation(spec,question,facts,focus,*,session=None,protocol=None,scope='',effort=None,disable_thinking=False,**context):
    if spec.provider=='go':
        _,instructions,task=explanation_prompt(question,facts,focus,plain=True,**context)
        instructions='Write the explanatory caption for a CMI dashboard card. '+instructions
        reply=unwrap(go_text(spec,session,protocol,instructions,task,
                             effort=effort,disable_thinking=disable_thinking))
        # Older and compatible servers may still return the requested caption in a JSON envelope.
        result=dict(fact=focus,comment=reply)
        if reply.startswith('{'):
            payload=parse_json(reply)
            check(isinstance(payload,dict) and isinstance(payload.get('comment'),str),'API yanıtı analiz biçimiyle uyumlu değil.')
            result['comment']=payload['comment']
            if isinstance(payload.get('fact'),str) and payload['fact'] in facts:
                result['fact']=payload['fact']
        return validate_explanation(result,facts,secret=spec.key.get_secret_value(),scope=scope)
    schema,instructions,task=explanation_prompt(question,facts,focus,**context)
    return validate_explanation(parse_json(responses_text(API+'/responses',spec,instructions,task,schema=schema)),
                                facts,secret=spec.key.get_secret_value(),scope=scope)


def report_text(ai,instructions,task,session_id):
    """Request a bounded brief; keep complete passages when the provider hits its cap."""
    if ai.provider=='go':
        protocol=ai.go_route()
        disable_thinking=protocol=='messages' and ai.go_toggle
        effort=None if disable_thinking else ai.go_effort
        budget=REPORT_TOKENS
        if not disable_thinking and effort not in ('none','minimal','low'):
            cap=ai.go_output_limit or HIGH_REASONING_REPORT_TOKENS
            budget=max(REPORT_TOKENS,min(HIGH_REASONING_REPORT_TOKENS,cap))
        return visible_output(*go_payload(ai.api,session_id,protocol,
                              'Write the narrative fields for a CMI report. '+instructions,task,
                              budget=budget,effort=effort,disable_thinking=disable_thinking,
                              timeout=REPORT_TIMEOUT))
    if ai.provider=='openai':
        payload=responses_payload(API+'/responses',ai.api,instructions,task,budget=REPORT_TOKENS,timeout=REPORT_TIMEOUT)
        return visible_output(payload,'responses')
    if ai.provider=='local':
        body=dict(model=ai.model,max_tokens=LOCAL_REPORT_TOKENS,stream=False,messages=[
            {'role':'system','content':instructions},{'role':'user','content':task}])
        result=request_json(f'http://127.0.0.1:{ai.port}/v1/chat/completions',body=body,timeout=REPORT_TIMEOUT)
        return visible_output(result,'chat-completions')
    schema=dict(type='object',additionalProperties=False,required=['text'],
                properties={'text':{'type':'string'}})
    with tempfile.TemporaryDirectory() as wd:
        answer=codex_request(exe('codex'),wd,codex_environment(wd),schema,instructions,task,
                             timeout=REPORT_TIMEOUT,**ai.codex)
    check(isinstance(answer,dict) and isinstance(answer.get('text'),str),'Model raporu geçerli metin içermiyor.')
    return ModelOutput(answer['text'])


class Session:
    """Settings can lower an operator limit, never replenish already spent requests."""
    def __init__(self,root=None):
        self.store=CredentialStore(root) if root is not None else None
        self.saved={}
        self.store_error=False
        self.active_saved=None
        value=os.getenv('CMI_LIVE_REQUESTS')
        self.ceiling=max(0,int(value)) if value is not None else None
        self.limit=self.ceiling if value is not None else 0
        self.used=0
        self.revision=0
        self.provider='rules'
        self.api=None
        self.codex={}
        self.chart='codex'
        self.chart_model=''
        self.go_protocol=None
        self.go_effort=None
        self.go_low_effort=False
        self.go_toggle=False
        self.go_output_limit=None
        self.threads={}
        self.port=os.getenv('CMI_LOCAL_PORT')
        self.model=os.getenv('CMI_LOCAL_MODEL') if self.port else None
        if not (self.port and self.port.isdigit() and len(self.port)<=5 and 1024<=int(self.port)<=65535
                and valid_model(self.model,True)):
            self.model=self.port=None
        self.load_saved()

    def load_saved(self):
        if self.store is None:
            return
        try:
            content=self.store.load()
            profiles=content.get('profiles',{})
            keys={}
            for provider in ('go','openai'):
                if provider in profiles:
                    spec=Connection.model_validate(profiles[provider])
                    check(spec.provider==provider and spec.reuse_revision is None,'Geçersiz kayıtlı bağlantı.')
                    spec.validate_fields(self)
                    keys[provider]=spec
            self.saved=keys
            active=content.get('active')
            if active in keys and self.ceiling!=0:
                spec=keys[active]
                configured=spec.limit
                if self.ceiling is not None and (configured is None or configured>self.ceiling):
                    spec=spec.model_copy(update={'limit':self.ceiling})
                self.active_saved=active
                self.activate(spec)
        except Exception:
            self.store_error=True

    def persist(self,profiles,active):
        check(self.store and self.store.mode,'Bu cihazda güvenli anahtar deposu kullanılamıyor.')
        payload={}
        for provider,spec in profiles.items():
            payload[provider]=spec.model_dump(exclude={'key','reuse_revision'})
            payload[provider]['key']=spec.key.get_secret_value()
        self.store.save({'active':active,'profiles':payload})
        self.saved=profiles
        self.active_saved=active
        self.store_error=False

    def contains_credential(self,text):
        return any(c and c.key.get_secret_value() in text for c in (self.api,*self.saved.values()))

    def forget(self,provider):
        if provider in self.saved:
            remaining={p:s for p,s in self.saved.items() if p!=provider}
            self.persist(remaining,None if provider==self.active_saved else self.active_saved)
        if self.provider==provider:
            self.activate(Connection(provider='rules'))

    @property
    def left(self):
        return None if self.limit is None else max(0,self.limit-self.used)

    def public(self):
        return dict(provider=self.provider,limit=self.limit,used=self.used,ceiling=self.ceiling,
                    revision=self.revision,port=self.port,chart=self.chart,chart_model=self.chart_model,codex=self.codex,
                    api_model=self.api.model if self.api else None,storage=self.store.mode if self.store else None,
                    storage_error=self.store_error,saved_models={provider:s.model for provider,s in self.saved.items()})

    def apply(self,spec):
        if spec.provider in REMOTE:
            limit=self.ceiling if spec.limit is None else spec.limit
            check(limit is None or (self.used < limit and (self.ceiling is None or limit<=self.ceiling)),
                  'Oturum sınırını ve kullanılan istek sayısını kontrol edin.')
            if spec.provider=='codex':
                inspect_connection(spec)
        if spec.remember and spec.provider in ('openai','go'):
            stored=spec.model_copy(update={'reuse_revision':None})
            self.persist({**self.saved,spec.provider:stored},spec.provider)
        elif self.active_saved is not None or spec.provider in self.saved:
            profiles={p:s for p,s in self.saved.items() if p!=spec.provider}
            self.persist(profiles,None)
        self.activate(spec)

    def activate(self,spec):
        self.limit=(spec.limit if spec.limit is not None else self.ceiling) if spec.provider in REMOTE else 0
        self.api=spec if spec.provider in ('openai','go') else None
        self.codex=dict(model=spec.model,effort=spec.effort) if spec.provider=='codex' else {}
        self.chart=spec.chart or (spec.provider if spec.provider in REMOTE else 'codex')
        self.chart_model=spec.chart_model
        self.go_protocol=None
        self.go_effort=None
        self.go_low_effort=False
        self.go_toggle=False
        self.go_output_limit=None
        self.threads.clear()
        if spec.provider=='local':
            self.model,self.port=spec.model,spec.port
        elif spec.provider=='rules':
            self.model=self.port=None
        self.provider=spec.provider
        self.revision+=1

    def go_route(self):
        if self.go_protocol is None:
            model=next((m for m in go_catalog() if m['id']==self.api.model),None)
            if model:
                self.go_protocol=model['protocol']
                self.go_effort=model.get('effort')
                self.go_low_effort=model.get('low_effort',False)
                self.go_toggle=model.get('toggle',False)
                self.go_output_limit=model.get('output_limit')
        check(self.go_protocol,'Model Go listesinde yok.')
        return self.go_protocol

    def charge(self):
        check(self.left!=0,'Bu oturumda dış istek izni kalmadı.')
        self.used+=1
