"""On-demand GitHub Releases updates, limited to the original private repository."""

import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from email.parser import BytesParser

from . import __version__
from ._boot import BASE, STORE, state, tree, resolve, version
from .ingest import check

REPOSITORY = "canyrtcn/customer-migration-intelligence"
REPOSITORY_ID = 1500603048
DIST = "customer_migration_intelligence"
MIB = 1024**2
MAX_ASSET = 2 * MIB
LOCK = threading.Lock()


def github(endpoint="", binary=False):
    """The signed-in gh process manages authentication. No credential crosses the API."""
    cli = shutil.which("gh")
    check(cli, "GitHub CLI (gh) bulunamadı")
    args = [
        cli,
        "api",
        "--hostname",
        "github.com",
        "--method",
        "GET",
        "repos/" + REPOSITORY + endpoint,
    ]
    if binary:
        args += ["-H", "Accept: application/octet-stream"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("CMI_")}
    env.update(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    try:
        result = subprocess.run(
            args, capture_output=True, timeout=35, env=env, stdin=subprocess.DEVNULL
        )
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub bağlantısı zaman aşımına uğradı") from None
    if endpoint == "/releases/latest" and result.returncode and b"HTTP 404" in result.stderr:
        return None
    check(result.returncode == 0, "GitHub bağlantısı ve gh özel depo yetkisini kontrol edin")
    check(len(result.stdout) <= MAX_ASSET, "GitHub yanıt boyutu aşıldı")
    return result.stdout if binary else json.loads(result.stdout)


def latest(fetch):
    repo = fetch()
    check(
        repo.get("private") is True
        and repo.get("visibility") == "private"
        and repo.get("full_name") == REPOSITORY
        and repo.get("id") == REPOSITORY_ID,
        "Beklenen özel depo doğrulanamadı",
    )
    release = fetch("/releases/latest")
    if not release:
        return None
    check(
        release.get("draft") is False and release.get("prerelease") is False,
        "Kararlı sürüm gerekli",
    )
    tag = release["tag_name"]
    check(tag.startswith("v"), "Geçersiz sürüm etiketi")
    name = tag[1:]
    if version(name) <= version(__version__):
        return {"version": name}
    check(version(name)[0] == version(BASE)[0], "Ana sürüm değişimi için ayrı kurulum gerekli")
    filename = f"{DIST}-{name}-py3-none-any.whl"
    assets = [a for a in release["assets"] if a.get("name") == filename]
    check(len(assets) == 1 and assets[0].get("state") == "uploaded", "Uyumlu wheel bulunamadı")
    a = assets[0]
    check(type(a.get("size")) is int and 0 < a["size"] <= MAX_ASSET, "Paket boyutu aşıldı")
    check(type(a.get("id")) is int and a["id"] > 0, "Geçersiz varlık")
    check(re.fullmatch(r"sha256:[a-f0-9]{64}", a.get("digest") or ""), "Paket özeti eksik")
    return dict(version=name, asset=a["id"], size=a["size"], digest=a["digest"][7:])


def unpack(data, plan, dest):
    check(
        len(data) == plan["size"] and hashlib.sha256(data).hexdigest() == plan["digest"],
        "Paket özeti uyuşmuyor",
    )
    dist = f"{DIST}-{plan['version']}.dist-info/"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = z.infolist()
        check(len(files) <= 150 and sum(f.file_size for f in files) <= 8 * MIB, "Wheel boyutu")
        names = set()
        for item in files:
            p = item.filename.rstrip("/")
            check(
                item.orig_filename == item.filename
                and re.fullmatch(r"[A-Za-z0-9._/-]+", p)
                and not any(
                    part in ("", ".", "..") or part.endswith(".") or part.lower() == "__pycache__"
                    for part in p.split("/")
                ),
                "Geçersiz paket yolu",
            )
            check(
                (item.filename.startswith("cmi/") or item.filename.startswith(dist))
                and p.lower() not in names
                and (item.external_attr >> 28) in ((0, 4) if item.is_dir() else (0, 8)),
                "Geçersiz paket içeriği",
            )
            names.add(p.lower())
        required = {
            "cmi/__init__.py",
            "cmi/server.py",
            "cmi/mcp.py",
            "cmi/static/index.html",
            "cmi/data/demo.json",
            "cmi/data/uci.json",
            "cmi/updates.py",
            dist + "METADATA",
            dist + "WHEEL",
        }
        check(required.issubset(z.namelist()), "Paket eksik")
        meta = BytesParser().parsebytes(z.read(dist + "METADATA"))
        check(
            meta["Name"] == "customer-migration-intelligence"
            and meta["Version"] == plan["version"]
            and str(meta["Requires-Python"]).replace(" ", "") == ">=3.13,<3.14"
            and b"Tag: py3-none-any" in z.read(dist + "WHEEL"),
            "Uyumsuz paket",
        )
        for requirement in meta.get_all("Requires-Dist", []):
            if ";" in requirement:
                marker = requirement.split(";", 1)[1]
                if " or " not in marker.lower() and re.fullmatch(
                    r"\s*(?:.+\band\s+)?extra\s*==\s*['\"][A-Za-z0-9._-]+['\"]\s*",
                    marker,
                ):
                    continue
            match = re.fullmatch(r"([\w.-]+)==([\w.]+)", requirement)
            try:
                compatible = match and importlib.metadata.version(match[1]) == match[2]
            except importlib.metadata.PackageNotFoundError:
                compatible = False
            check(compatible, "Bağımlılıklar değişti. Ayrı kurulum gerekli")
        for f in files:
            if f.filename.startswith("cmi/") and not f.is_dir():
                target = dest / f.filename
                check(target.resolve().is_relative_to(dest.resolve()), "Paket yolu kapsam dışında")
                target.parent.mkdir(exist_ok=True, parents=True)
                buf = z.read(f)
                if f.filename.endswith(".py"):
                    compile(buf, f.filename, "exec")
                target.write_bytes(buf)
    return tree(dest / "cmi")


def commit(store, changes):
    with tempfile.NamedTemporaryFile(mode="w", dir=store, delete=False, encoding="utf8") as f:
        json.dump(changes, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    Path(f.name).replace(store / "active.json")


def brief(selected):
    return selected["version"] if selected else BASE


class Updater:
    def __init__(self, store=STORE, fetch=github):
        self.store = store
        self.fetch = fetch
        self.preview = None

    def status(self):
        try:
            s = state(self.store)
            target = brief(s["current"])
            version(target)
            version(brief(s["previous"]))
        except (ValueError, KeyError, TypeError, OSError):
            return dict(running=__version__, target=__version__, repo=REPOSITORY,
                        writable=False, previous=None, damaged=True)
        return dict(
            running=__version__,
            target=target,
            repo=REPOSITORY,
            writable=self.store is not None and not self.store.is_symlink(),
            previous=brief(s["previous"]) if s["current"] else None,
        )

    def inspect(self):
        with LOCK:
            self.preview = None
            release = latest(self.fetch)
            if not release or "asset" not in release:
                return dict(available=False, version=release and release["version"])
            token = secrets.token_urlsafe(20)
            self.preview = (token, time.monotonic() + 600, release, state(self.store))
            return dict(available=True, token=token, **release)

    def install(self, token):
        with LOCK:
            preview, self.preview = self.preview, None
            check(
                preview
                and secrets.compare_digest(preview[0], token)
                and preview[1] > time.monotonic(),
                "Güncelleme onayını yenileyin",
            )
            _, _, plan, old = preview
            check(self.status()["writable"], "Sanal ortam gerekli")
            store = self.store
            check(
                old == state(store) and brief(old["current"]) == __version__,
                "Önce uygulamayı yeniden açın",
            )
            check(latest(self.fetch) == plan, "Yayın değişti. Yeniden kontrol edin")
            store.mkdir(exist_ok=True, mode=0o700)
            check(
                store.resolve() == store and shutil.disk_usage(store).free >= 64 * MIB,
                "Güncelleme alanı yetersiz",
            )
            check(
                sum(p.stat().st_size for p in store.rglob("*") if p.is_file()) <= 24 * MIB,
                "Güncelleme disk bütçesi doldu",
            )
            buf = self.fetch("/releases/assets/" + str(plan["asset"]), binary=True)
            dest = store / plan["digest"]
            with tempfile.TemporaryDirectory(dir=store) as tmp:
                path = Path(tmp)
                digest = unpack(buf, plan, path)
                selected = dict(version=plan["version"], digest=plan["digest"], tree=digest)
                if not dest.exists():
                    dest.mkdir()
                    (path / "cmi").rename(dest / "cmi")
                resolve(store, selected)
            check(state(store) == old, "Kurulum değişti")
            commit(store, {"current": selected, "previous": old["current"]})
            self.retire(old["previous"])
            return self.status()

    def retire(self, obsolete):
        if not obsolete:
            return
        try:
            _, path = resolve(self.store, obsolete)
            if path and Path(path).parent.parent == self.store:
                shutil.rmtree(Path(path))
                Path(path).parent.rmdir()
        except (OSError, ValueError):
            pass  # A modified or busy directory is left untouched.

    def rollback(self, target):
        with LOCK:
            s = state(self.store)
            check(
                self.status()["writable"] and s["current"] and target == brief(s["current"]),
                "Sürüm değişti veya geri dönülecek sürüm yok",
            )
            resolve(self.store, s["previous"])
            commit(self.store, {"current": s["previous"], "previous": None})
            self.preview = None
            return self.status()
