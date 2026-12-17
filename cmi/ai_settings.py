"""Per-process assistant connections. Private keys never enter the workspace or client state."""
import json
import os
import re
import subprocess
import tempfile
import threading
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .assistant import (check_codex_login, codex_environment, exe,
                        explanation_prompt, validate_explanation, valid_model, EFFORTS)
from .ingest import check, PublicError

API = 'https://api.openai.com/v1'
GO = 'https://opencode.ai/inference/go'
REMOTE=('codex','openai','go')


def codex_models():
    """Read model metadata over stdio. No thread or inference request is created."""
    requests=[dict(method='initialize',id=1,params=dict(clientInfo=dict(name='cmi',version='1.3.0'))),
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


class Connection(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    provider: Literal['codex','openai','go','local','rules']
    model: str = Field(default='',max_length=96)
    key: SecretStr | None = None
    reuse_revision: int | None = Field(default=None,ge=1)
    port: int | None = Field(default=None,ge=1024,le=65535)
    limit: int | None = Field(default=None,ge=1,le=9007199254740991)
    effort: str = ''
    chart: Literal['codex','gemini','deepseek','ember','go'] | None = None

    def validate_fields(self,session):
        if self.reuse_revision is not None:
            check(self.provider in ('openai','go') and self.provider==session.provider and self.key is None and session.api and
                  self.reuse_revision==session.revision and self.model==session.api.model,
                  'Oturum veya model değişti. API anahtarını yeniden girin.')
            self.key=session.api.key
        check(not self.effort or self.provider=='codex' and self.effort in EFFORTS,'Geçersiz akıl yürütme düzeyi.')
        check(self.chart!='go' or self.provider=='go','OpenCode Go API anahtarı gerekli.')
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


def request_json(url, *, key=None, body=None, transport=None, session=None):
    """Fixed destinations only, no redirects, proxy environment, raw errors or retries."""
    if key:
        check(url.startswith(API+'/') or url in {GO+'/v1/usage',GO+'/v1/models',GO+'/openai/v1/chat/completions'},'Geçersiz API adresi.')
    else:
        check(re.fullmatch(r'http://127\.0\.0\.1:\d+/v1/models',url),'Geçersiz yerel adres.')
    headers={'Authorization':'Bearer '+key.get_secret_value()} if key else {}
    if url.startswith(GO+'/'):
        headers['User-Agent']='CustomerMigrationIntelligence/1.3.0'
        if session:headers['x-opencode-session']=session
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, transport=transport,
                          timeout=45 if body else 8) as client:
            with client.stream('POST' if body else 'GET',url,headers=headers,json=body) as response:
                errors={401:'API anahtarı reddedildi.',403:'Bu model için erişim izni yok.',
                        404:'Model bulunamadı. Model kimliğini kontrol edin.',
                        429:'İstek sınırı veya API bakiyesi yetersiz.',
                        400:'Model bu yanıt biçimini kabul etmedi.'}
                check(response.status_code==200,errors.get(response.status_code,'Bağlantı başarısız. Sunucuyu kontrol edin.'))
                raw=bytearray()
                for block in response.iter_bytes(8192):
                    raw.extend(block)
                    check(len(raw)<=262144,'Model yanıtı çok büyük.')
        data=json.loads(raw)
        check(isinstance(data,dict),'Beklenmeyen model yanıtı.')
        return data
    except httpx.TimeoutException:
        raise PublicError('Bağlantı zaman aşımına uğradı. Otomatik tekrar yapılmadı.') from None
    except (httpx.HTTPError,OSError,json.JSONDecodeError,UnicodeError):
        raise PublicError('Model sunucusuna ulaşılamadı veya geçersiz yanıt alındı.') from None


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
        result=request_json(f'http://127.0.0.1:{spec.port}/v1/models')
        check(any(isinstance(m,dict) and m.get('id')==spec.model for m in result.get('data',[])),
              'Model, yerel sunucunun model listesinde yok.')
        return 'Model yerel listede bulundu. Araç çağrıları sınanmadı.'
    return 'Yerel açıklamalar bağlantı gerektirmez.'


def check_go(spec,models=False):
    usage=request_json(GO+'/v1/usage',key=spec.key).get('usage') or {}
    check(all(usage.get(k,{}).get('status')=='ok' and 0<=usage[k].get('percent',100)<95
              for k in ('rolling','weekly','monthly')),'Go kotası denetlenemedi veya sınıra yaklaşıldı.')
    if models:
        catalog=request_json(GO+'/v1/models',key=spec.key)
        check(any(m.get('id')==spec.model for m in catalog.get('data',[])),'Model Go listesinde yok.')


def go_spec(spec,session,instructions,task,schema):
    """Generate a constrained dashboard specification. No executable model output."""
    check_go(spec)
    prompt=instructions+' Return a single JSON object matching this schema. '+json.dumps(schema)
    body=dict(model=spec.model,max_tokens=2048,stream=False,messages=[
        dict(role='system',content=prompt),dict(role='user',content=task)])
    result=request_json(GO+'/openai/v1/chat/completions',key=spec.key,body=body,session=session)
    try:
        msg=result['choices'][0]['message']
        check(not msg.get('tool_calls'),'Beklenmeyen araç çağrısı.')
        raw=msg['content'].strip()
        return json.loads(re.sub(r'^\x60{3}(?:json)?\s*|\s*\x60{3}$','',raw))
    except (KeyError,TypeError,AttributeError,IndexError,json.JSONDecodeError):
        raise PublicError('API yanıtı analiz biçimiyle uyumlu değil.') from None


def api_explanation(spec,question,facts,focus,*,session=None,**context):
    schema,instructions,task=explanation_prompt(question,facts,focus,**context)
    if spec.provider=='go':
        instructions=('Build a CMI dashboard card as JSON. Bind fact to an existing dataset key and write its '
                      'accessible explanatory caption in comment. '+instructions)
        result=go_spec(spec,session,instructions,task,schema)
        return validate_explanation(result,facts)
    body=dict(model=spec.model,store=False,max_output_tokens=2048,instructions=instructions,
              input=task,text={'format':dict(type='json_schema',name='explanation',strict=True,schema=schema)})
    result=request_json(API+'/responses',key=spec.key,body=body)
    check(result.get('status')=='completed','API yanıtı tamamlanmadı. Otomatik tekrar yapılmadı.')
    try:
        texts=[part['text'] for item in result['output'] if item['type']=='message'
               for part in item['content'] if part['type']=='output_text']
        check(len(texts)==1,'Tek bir açıklama bekleniyor.')
        return validate_explanation(json.loads(texts[0]),facts)
    except (KeyError,TypeError,json.JSONDecodeError):
        raise PublicError('API yanıtı analiz biçimiyle uyumlu değil.') from None


class Session:
    """Settings can lower an operator limit, never replenish already spent requests."""
    def __init__(self):
        value=os.getenv('CMI_LIVE_REQUESTS')
        self.ceiling=max(0,int(value)) if value is not None else None
        self.limit=self.ceiling if value is not None else 0
        self.used=0
        self.revision=0
        self.provider='rules'
        self.api=None
        self.codex={}
        self.chart='codex'
        self.threads={}
        self.port=os.getenv('CMI_LOCAL_PORT')
        self.model=os.getenv('CMI_LOCAL_MODEL') if self.port else None
        if not (self.port and self.port.isdigit() and len(self.port)<=5 and 1024<=int(self.port)<=65535
                and valid_model(self.model,True)):
            self.model=self.port=None

    @property
    def left(self):
        return None if self.limit is None else max(0,self.limit-self.used)

    def public(self):
        return dict(provider=self.provider,limit=self.limit,used=self.used,ceiling=self.ceiling,
                    revision=self.revision,port=self.port,chart=self.chart,codex=self.codex,api_model=self.api.model if self.api else None)

    def apply(self,spec):
        if spec.provider in REMOTE:
            limit=self.ceiling if spec.limit is None else spec.limit
            check(limit is None or (self.used < limit and (self.ceiling is None or limit<=self.ceiling)),
                  'Oturum sınırını ve kullanılan istek sayısını kontrol edin.')
            if spec.provider=='codex':
                inspect_connection(spec)
            self.limit=limit
        else:
            self.limit=0
        self.api=spec if spec.provider in ('openai','go') else None
        self.codex=dict(model=spec.model,effort=spec.effort) if spec.provider=='codex' else {}
        self.chart=spec.chart or ('go' if spec.provider=='go' else 'codex')
        self.threads.clear()
        if spec.provider=='local':
            self.model,self.port=spec.model,spec.port
        elif spec.provider=='rules':
            self.model=self.port=None
        self.provider=spec.provider
        self.revision+=1

    def charge(self):
        check(self.left!=0,'Bu oturumda dış istek izni kalmadı.')
        self.used+=1
