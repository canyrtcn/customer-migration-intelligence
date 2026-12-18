"""Stable loader for approved, side-by-side releases. Never import from a data directory."""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

BASE = "1.7.0"
STORE = Path(sys.prefix).resolve() / ".cmi-releases" if sys.prefix != sys.base_prefix else None
TAG = re.compile(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}")
HASH = re.compile("[a-f0-9]{64}")


def version(value):
    if not isinstance(value, str) or not TAG.fullmatch(value):
        raise ValueError("Geçersiz sürüm")
    return tuple(map(int, value.split(".")))


def state(store):
    if store and (store / "active.json").is_file():
        return json.loads((store / "active.json").read_text(encoding="utf8"))
    return {"current": None, "previous": None}


def tree(folder):
    digest = hashlib.sha256()
    total = 0
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Eksik uygulama klasörü")
    for f in sorted(folder.rglob("*"), key=lambda p: p.as_posix()):
        if f.is_symlink():
            raise ValueError("Geçersiz bağlantı")
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        total += f.stat().st_size
        if total > 8 * 1024**2:
            raise ValueError("Kurulum boyutu")
        digest.update(f.relative_to(folder).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(f.read_bytes()).digest())
    return digest.hexdigest()


def resolve(store, selected):
    if not selected or version(selected["version"]) <= version(BASE):
        return BASE, None
    key = selected["digest"]
    if not HASH.fullmatch(key):
        raise ValueError("Geçersiz paket kimliği")
    path = store / key / "cmi"
    if path.resolve() != path or tree(path) != selected["tree"]:
        raise ValueError("Yerel paket değişti")
    return selected["version"], str(path)


def active():
    if os.getenv("CMI_BASE_ONLY") == "1":
        return BASE, None
    try:
        return resolve(STORE, state(STORE)["current"])
    except (OSError, ValueError, TypeError, KeyError):
        return BASE, None
