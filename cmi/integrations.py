"""Session connections for read-only imports and aggregate MCP tools."""

import json
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .connectors import remote, sql
from .ingest import PublicError, check
from .mcp import query
from .mcp_http import http_snapshot


class Integration(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', hide_input_in_errors=True, frozen=True)
    kind: Literal['sqlite','rest','mcp']
    address: SecretStr | None = None
    token: SecretStr | None = None
    mode: Literal['demo','uci','operator','http'] = 'demo'
    tool: str = Field(default='snapshot',pattern=r'^[a-zA-Z][a-zA-Z0-9._-]{0,63}$')
    fingerprint: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')

    def location(self):
        value=self.address.get_secret_value() if self.address else ''
        check(0<len(value)<=2048 and all(ord(c)>=32 for c in value),'Bağlantı adresini kontrol edin.')
        return value

    def credential(self):
        value=self.token.get_secret_value() if self.token else ''
        check(not value or re.fullmatch(r'[A-Za-z0-9._~+/=-]{1,1024}',value),'Erişim belirteci biçimini kontrol edin.')
        return value


class Integrations:
    def __init__(self):
        self.session={}
        self.operator={}
        sqlite=os.getenv('CMI_SQLITE')
        rest=os.getenv('CMI_REST')
        if sqlite:
            self.operator['sqlite']=Integration(kind='sqlite',address=SecretStr(str(Path(sqlite).absolute())))
        if rest:
            token=os.getenv('CMI_REST_TOKEN')
            self.operator['rest']=Integration(kind='rest',address=SecretStr(rest),token=SecretStr(token) if token else None)
        self.command=os.getenv('CMI_MCP_COMMAND')
        self.operator_tool=os.getenv('CMI_MCP_TOOL','snapshot')
        self.operator_pin=os.getenv('CMI_MCP_SHA256')
        if self.command and self.operator_pin:
            self.operator['mcp']=Integration(kind='mcp',mode='operator')

    def current(self,kind):
        return self.session.get(kind) or self.operator.get(kind)

    def public(self):
        mcp=self.current('mcp')
        return dict(
            sources={kind:('session' if kind in self.session else 'operator' if kind in self.operator else 'off')
                     for kind in ('sqlite','rest')},
            mcp=(mcp.mode if mcp else 'demo'),
            operator_mcp='mcp' in self.operator,
        )

    def source(self,spec,*,probe=False):
        address=spec.location()
        try:
            if spec.kind=='sqlite':
                check(spec.token is None and Path(address).is_absolute(),'Var olan bir SQLite dosyasının tam yolunu girin.')
                return sql(address,probe=probe)
            return remote(address,spec.credential(),probe=probe)
        except PublicError:
            raise
        except Exception:
            if spec.kind=='sqlite':
                raise PublicError('SQLite açılamadı veya cmi_events şeması geçersiz.') from None
            raise PublicError('REST adresine ulaşılamadı veya olay şeması geçersiz.') from None

    def collect(self,kind):
        spec=self.current(kind)
        check(spec,'Bağlantıyı Entegrasyonlar bölümünde ayarlayın.')
        return self.source(spec)

    def snapshot(self,spec=None):
        spec=spec or self.current('mcp') or Integration(kind='mcp')
        if spec.mode=='http':
            check(spec.fingerprint,'MCP aracını önce doğrulayın.')
            return http_snapshot(spec.location(),spec.credential(),spec.tool,spec.fingerprint)
        if spec.mode=='operator':
            check(self.command and self.operator_pin,'Onaylı yerel MCP sunucusu yapılandırılmadı.')
            try:
                return query(json.loads(self.command),self.operator_tool,self.operator_pin)
            except PublicError:
                raise
            except Exception:
                raise PublicError('Yerel MCP sunucusu yanıt vermedi.') from None
        return query(profile=spec.mode)

    def probe(self,spec):
        if spec.kind!='mcp':
            _,quality=self.source(spec,probe=True)
            return {'rows':quality['raw']}
        if spec.mode=='http':
            return http_snapshot(spec.location(),spec.credential(),spec.tool)
        check(spec.address is None and spec.token is None,'MCP bağlantı alanlarını kontrol edin.')
        return self.snapshot(spec)

    def save(self,spec):
        result=self.probe(spec)
        if spec.kind=='mcp' and spec.mode=='http':
            check(spec.fingerprint==result['fingerprint'],'MCP aracını önce doğrulayın.')
        self.session[spec.kind]=spec
        return result

    def disconnect(self,kind):
        self.session.pop(kind,None)
        if kind=='mcp':
            self.session['mcp']=Integration(kind='mcp',mode='demo')
        else:
            self.operator.pop(kind,None)
