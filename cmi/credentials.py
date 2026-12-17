"""One encrypted AI profile per workspace. Never falls back to a plaintext keyring."""

import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from .ingest import PublicError

SERVICE = 'Customer Migration Intelligence'
ENTROPY = b'CMI credential profiles v1'
MAX_PROFILE = 16384


class DataBlob(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('data', ct.POINTER(ct.c_ubyte))]


def dpapi(data, *, decrypt=False):
    """Protect for the current Windows sign-in and suppress interactive DPAPI prompts."""
    crypt = ct.WinDLL('crypt32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    buffer = ct.create_string_buffer(data)
    salt = ct.create_string_buffer(ENTROPY)
    source = DataBlob(len(data), ct.cast(buffer, ct.POINTER(ct.c_ubyte)))
    entropy = DataBlob(len(ENTROPY), ct.cast(salt, ct.POINTER(ct.c_ubyte)))
    result = DataBlob()
    method = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    method.argtypes = [ct.POINTER(DataBlob), ct.c_void_p if decrypt else wt.LPCWSTR,
                       ct.POINTER(DataBlob), ct.c_void_p, ct.c_void_p, wt.DWORD, ct.POINTER(DataBlob)]
    method.restype = wt.BOOL
    try:
        if not method(ct.byref(source), None, ct.byref(entropy), None, None, 1, ct.byref(result)):
            raise OSError('DPAPI')
        return ct.string_at(result.data,result.size)
    finally:
        ct.memset(buffer,0,len(buffer))
        if result.data:
            ct.memset(result.data,0,result.size)
            kernel.LocalFree(result.data)


class CredentialStore:
    def __init__(self, root):
        self.path = Path(root).resolve()/'.ai-credentials.dpapi'
        self.account = hashlib.sha256(str(self.path.parent).encode('utf8')).hexdigest()
        self.backend = None
        self.mode = 'dpapi' if os.name=='nt' else None
        if self.mode is None:
            # Optional OS services only. Never accept a configured plaintext backend.
            try:
                if sys.platform=='darwin':
                    from keyring.backends.macOS import Keyring
                else:
                    from keyring.backends.SecretService import Keyring
                backend = Keyring()
                if backend.priority>0:
                    self.backend=backend
                    self.mode='keyring'
            except Exception:
                pass

    def load(self):
        if self.mode is None:
            return {}
        try:
            if self.mode=='dpapi':
                if not self.path.exists():
                    return {}
                if self.path.is_symlink() or self.path.stat().st_size>MAX_PROFILE:
                    raise OSError('Invalid protected profile')
                clear=dpapi(self.path.read_bytes(),decrypt=True)
            else:
                clear=self.backend.get_password(SERVICE,self.account)
            data=json.loads(clear) if clear else {}
            if not isinstance(data,dict) or (clear and len(clear)>MAX_PROFILE):
                raise ValueError('Invalid protected profile')
            return data
        except Exception:
            raise PublicError('Güvenli anahtar deposu okunamadı.') from None

    def save(self, value):
        if self.mode is None:
            raise PublicError('Bu cihazda güvenli anahtar deposu kullanılamıyor.')
        tmp=None
        try:
            data=json.dumps(value,separators=(',',':'),ensure_ascii=True)
            if len(data)>8192:
                raise ValueError('Profile too large')
            if self.mode=='dpapi':
                # Temporary content is also encrypted. Replace only after the complete write.
                cipher=dpapi(data.encode('utf8'))
                with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix='.cmi-key-',delete=False) as f:
                    tmp=Path(f.name)
                    f.write(cipher)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp,self.path)
                tmp=None
            else:
                self.backend.set_password(SERVICE,self.account,data)
        except Exception:
            raise PublicError('Güvenli anahtar deposuna yazılamadı.') from None
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
