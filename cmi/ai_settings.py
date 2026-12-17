"""Per-process assistant connections. Private keys never enter the workspace or client state."""
import json
import os
import re
import subprocess
import tempfile
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .assistant import (check_codex_login, codex_environment, exe,
                        explanation_prompt, validate_explanation)
from .ingest import check

API = 'https://api.openai.com/v1'


class Connection(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    provider: Literal['codex','openai','local','rules']
    model: str = Field(default='',max_length=96)
    key: SecretStr | None = None
    reuse_revision: int | None = Field(default=None,ge=1)
    port: int | None = Field(default=None,ge=1024,le=65535)
    limit: int = Field(default=1,ge=1,le=10)

    def validate_fields(self,session):
        if self.reuse_revision is not None:
            check(self.provider=='openai' and self.key is None and session.api and
                  self.reuse_revision==session.revision and self.model==session.api.model,
                  'Oturum veya model değişti. API anahtarını yeniden girin.')
            self.key=session.api.key
        if self.provider in ('local','openai'):
            check(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,95}',self.model)
                  and not self.model.lower().startswith(('sk-','ghp_')), 'Model kimliğini kontrol edin.')
        else:
            check(not self.model,'Model bu bağlantıda sabittir.')
        if self.provider=='openai':
            check('/' not in self.model and self.key and
                  re.fullmatch(r'sk-[a-zA-Z0-9_-]{12,480}',self.key.get_secret_value()),
                  'OpenAI model kimliğini ve API anahtarı biçimini kontrol edin.')
        else:
            check(self.key is None,'Bu bağlantıda API anahtarı kullanılmaz.')
        check((self.provider=='local') == (self.port is not None),'Yerel model portunu kontrol edin.')


def request_json(url, *, key=None, body=None, transport=None):
    """Fixed destinations only, no redirects, proxy environment, raw errors or retries."""
    if key:
        check(url.startswith(API+'/'),'Geçersiz API adresi.')
    else:
        check(re.fullmatch(r'http://127\.0\.0\.1:\d+/v1/models',url),'Geçersiz yerel adres.')
    headers={'Authorization':'Bearer '+key.get_secret_value()} if key else {}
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
        raise ValueError('Bağlantı zaman aşımına uğradı. Otomatik tekrar yapılmadı.') from None
    except (httpx.HTTPError,OSError,json.JSONDecodeError,UnicodeError):
        raise ValueError('Model sunucusuna ulaşılamadı veya geçersiz yanıt alındı.') from None


def inspect_connection(spec):
    if spec.provider=='codex':
        try:
            with tempfile.TemporaryDirectory() as wd:
                check_codex_login(exe('codex'),wd,codex_environment(wd))
        except (OSError,subprocess.TimeoutExpired):
            raise ValueError('Codex çalıştırılamadı. İstemciyi ve oturumu kontrol edin.') from None
        return 'ChatGPT oturumu açık. Model yanıtı ve hesap kotası sınanmadı.'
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


def api_explanation(spec,question,facts,focus):
    schema,instructions,task=explanation_prompt(question,facts,focus)
    body=dict(model=spec.model,store=False,max_output_tokens=640,instructions=instructions,
              input=task,text={'format':dict(type='json_schema',name='explanation',strict=True,schema=schema)})
    result=request_json(API+'/responses',key=spec.key,body=body)
    check(result.get('status')=='completed','API yanıtı tamamlanmadı. Otomatik tekrar yapılmadı.')
    try:
        texts=[part['text'] for item in result['output'] if item['type']=='message'
               for part in item['content'] if part['type']=='output_text']
        check(len(texts)==1,'Tek bir açıklama bekleniyor.')
        return validate_explanation(json.loads(texts[0]),facts)
    except (KeyError,TypeError,json.JSONDecodeError):
        raise ValueError('API yanıtı analiz biçimiyle uyumlu değil.') from None


class Session:
    """Settings can lower an operator limit, never replenish already spent requests."""
    def __init__(self):
        value=os.getenv('CMI_LIVE_REQUESTS')
        self.ceiling=max(0,min(10,int(value))) if value is not None else 10
        self.limit=self.ceiling if value is not None else 0
        self.used=0
        self.revision=0
        self.provider='rules'
        self.api=None
        self.port=os.getenv('CMI_LOCAL_PORT')
        self.model=os.getenv('CMI_LOCAL_MODEL') if self.port else None

    @property
    def left(self):
        return max(0,self.limit-self.used)

    def public(self):
        return dict(provider=self.provider,limit=self.limit,used=self.used,ceiling=self.ceiling,
                    revision=self.revision,port=self.port,api_model=self.api.model if self.api else None)

    def apply(self,spec):
        if spec.provider in ('codex','openai'):
            check(self.used < spec.limit <= self.ceiling,'Oturum sınırını ve kullanılan istek sayısını kontrol edin.')
            if spec.provider=='codex':
                inspect_connection(spec)
            self.limit=spec.limit
        else:
            self.limit=0
        self.api=spec if spec.provider=='openai' else None
        if spec.provider=='local':
            self.model,self.port=spec.model,spec.port
        elif spec.provider=='rules':
            self.model=self.port=None
        self.provider=spec.provider
        self.revision+=1

    def charge(self):
        check(self.left>0,'Bu oturumda dış istek izni kalmadı.')
        self.used+=1
