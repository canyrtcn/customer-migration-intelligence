"""Streamable HTTP for a configured, argument-free MCP analytics tool."""

import json
import re
import time

import httpx

from .connectors import endpoint
from .ingest import PublicError, check
from .mcp import INFO, LEGACY, PREFIX, VERSION, snapshot_stock, tool_fingerprint

LIMIT = 65536
META = {PREFIX+'clientInfo': INFO, PREFIX+'protocolVersion': VERSION, PREFIX+'clientCapabilities': {}}


def http_snapshot(url, token, name, fingerprint=None, *, transport=None):
    """Inspect one read-only schema, or invoke it when its digest is already approved."""
    endpoint(url)
    headers = {'Accept': 'application/json, text/event-stream'}
    if token:
        headers['Authorization'] = 'Bearer '+token
    deadline = time.monotonic()+25
    sequence = 0

    def messages(response):
        content_type = response.headers.get('content-type','').split(';',1)[0]
        check(content_type in ('application/json','text/event-stream'),'MCP HTTP yanıt türü geçersiz.')
        pending = bytearray()
        received = 0
        for chunk in response.iter_bytes():
            received += len(chunk)
            check(received<=LIMIT and time.monotonic()<deadline,'MCP HTTP süre veya boyut sınırı.')
            pending.extend(chunk)
            if content_type=='text/event-stream':
                pending = bytearray(pending.replace(b'\r\n',b'\n'))
                while b'\n\n' in pending:
                    block,_,pending = pending.partition(b'\n\n')
                    data = b'\n'.join(line[5:].lstrip(b' ') for line in block.splitlines() if line.startswith(b'data:'))
                    if data:
                        yield json.loads(data)
        if content_type=='application/json':
            yield json.loads(pending)

    try:
        with httpx.Client(timeout=5,trust_env=False,follow_redirects=False,transport=transport) as client:
            def call(method,params,*,discover=False,notify=False):
                nonlocal sequence
                sequence += 1
                request=dict(jsonrpc='2.0',method=method,params=params)
                if not notify:
                    request['id']=sequence
                request_headers=dict(headers)
                if headers.get('MCP-Protocol-Version')==VERSION:
                    request_headers['Mcp-Method']=method
                    request['params']=dict(params,_meta=META)
                    if method=='tools/call':
                        request_headers['Mcp-Name']=name
                check(time.monotonic()<deadline,'MCP HTTP süre veya boyut sınırı.')
                with client.stream('POST',url,headers=request_headers,json=request) as response:
                    check(response.status_code not in (401,403),'MCP erişimi reddedildi.')
                    if discover and response.status_code in (400,404,405):
                        return None,None
                    if notify:
                        check(response.status_code==202,'MCP oturum bildirimi reddedildi.')
                        return None,None
                    check(response.status_code==200,'MCP HTTP bağlantısı başarısız.')
                    for message in messages(response):
                        check(isinstance(message,dict) and message.get('jsonrpc')=='2.0','MCP yanıtı geçersiz.')
                        if 'id' not in message:
                            continue
                        check(message['id']==sequence,'MCP yanıtı geçersiz.')
                        if discover and message.get('error',{}).get('code') in (-32601,-32022):
                            return None,None
                        check('error' not in message and isinstance(message.get('result'),dict),'MCP yanıtı geçersiz.')
                        return message['result'],response.headers.get('Mcp-Session-Id')
                raise PublicError('MCP HTTP yanıtı eksik.')

            headers['MCP-Protocol-Version']=VERSION
            info,_=call('server/discover',{},discover=True)
            if info is None:
                headers['MCP-Protocol-Version']=LEGACY[0]
                initialized,session=call('initialize',dict(protocolVersion=LEGACY[0],clientInfo=INFO,capabilities={}))
                negotiated=initialized.get('protocolVersion')
                check(negotiated in LEGACY and 'tools' in initialized.get('capabilities',{}),'MCP sürümü desteklenmiyor.')
                headers['MCP-Protocol-Version']=negotiated
                if session:
                    check(re.fullmatch(r'[\x21-\x7e]{1,256}',session),'MCP yanıtı geçersiz.')
                    headers['Mcp-Session-Id']=session
                call('notifications/initialized',{},notify=True)
            else:
                check(VERSION in info.get('supportedVersions',[]) and 'tools' in info.get('capabilities',{}),
                      'MCP sürümü desteklenmiyor.')
            listed,_=call('tools/list',{})
            digest=tool_fingerprint(listed,name)
            if fingerprint is None:
                return {'fingerprint':digest}
            check(digest==fingerprint,'MCP araç şeması değişti. Bağlantıyı yeniden sınayın.')
            result,_=call('tools/call',dict(name=name,arguments={}))
            return snapshot_stock(result)
    except PublicError:
        raise
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError):
        raise PublicError('MCP HTTP bağlantısı başarısız.') from None
