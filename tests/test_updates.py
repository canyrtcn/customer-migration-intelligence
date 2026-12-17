"""Offline release integrity, rollback and subscription adapter checks."""

import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from fastapi.testclient import TestClient

from cmi._boot import BASE, resolve, state
from cmi.updates import DIST, REPOSITORY, REPOSITORY_ID, Updater, latest
from cmi.assistant import design
from cmi.server import create


def wheel(ver, extra=None, requires=()):
    buf = io.BytesIO()
    prefix = f"{DIST}-{ver}.dist-info/"
    req_lines = "".join(f"Requires-Dist: {r}\n" for r in requires)
    with ZipFile(buf, "w") as archive:
        archive.writestr(
            prefix + "METADATA",
            f"Name: customer-migration-intelligence\nVersion: {ver}\nRequires-Python: >=3.13, <3.14\n{req_lines}",
        )
        archive.writestr(prefix + "WHEEL", "Tag: py3-none-any\n")
        for name in (
            "__init__.py",
            "server.py",
            "mcp.py",
            "updates.py",
            "static/index.html",
            "data/demo.json",
            "data/uci.json",
        ):
            archive.writestr("cmi/" + name, "")
        if extra:
            # Preserve the literal wire filename, even on Windows.
            info = ZipInfo()
            info.filename = extra
            archive.writestr(info, "")
    return buf.getvalue()


class Registry:
    def __init__(self):
        self.repo = dict(private=True, visibility="private", full_name=REPOSITORY, id=REPOSITORY_ID)
        self.release("1.7.0")
        self.downloads = 0

    def release(self, v, extra=None, requires=()):
        self.blob = wheel(v, extra, requires)
        self.asset = dict(
            id=41,
            name=f"{DIST}-{v}-py3-none-any.whl",
            size=len(self.blob),
            state="uploaded",
            digest="sha256:" + hashlib.sha256(self.blob).hexdigest(),
        )
        self.data = dict(tag_name="v" + v, draft=False, prerelease=False, assets=[self.asset])

    def __call__(self, path="", binary=False):
        if path == "":
            return self.repo
        if path == "/releases/latest":
            return self.data
        assert path == "/releases/assets/41" and binary
        self.downloads += 1
        return self.blob


class Releases(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.registry = Registry()
        self.u = Updater(self.root / "releases", self.registry)

    def test_no_public_or_renamed_source(self):
        for key, val in [
            ("private", False),
            ("visibility", "public"),
            ("id", 1),
            ("full_name", "other/cmi"),
        ]:
            with patch.dict(self.registry.repo, {key: val}):
                with self.assertRaises(ValueError):
                    latest(self.registry)
        self.assertEqual(self.registry.downloads, 0)

    def test_no_downgrade_or_prerelease(self):
        for v in [BASE, "1.0.0"]:
            self.registry.release(v)
            self.assertFalse(self.u.inspect()["available"])
        for field in ["prerelease", "draft"]:
            with patch.dict(self.registry.data, {field: True}):
                with self.assertRaises(ValueError):
                    self.u.inspect()
        self.registry.data = None
        self.assertFalse(self.u.inspect()["available"])

    def test_newer_numeric(self):
        self.registry.release("1.10.0")
        self.assertTrue(self.u.inspect()["available"])

    def test_manifest_validation(self):
        for key, val in [
            ("size", 2**25),
            ("digest", None),
            ("name", "untrusted.zip"),
            ("state", "new"),
        ]:
            with patch.dict(self.registry.asset, {key: val}):
                with self.assertRaises(ValueError):
                    self.u.inspect()

    def test_plan_rechecked(self):
        token = self.u.inspect()["token"]
        self.registry.asset["id"] = 23
        with self.assertRaises(ValueError):
            self.u.install(token)
        self.assertEqual(self.registry.downloads, 0)

    def test_consumed_bad_digest(self):
        token = self.u.inspect()["token"]
        self.registry.blob = self.registry.blob[:-1] + b"X"
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.u.install(token)
        self.assertEqual(self.registry.downloads, 1)
        self.assertIsNone(state(self.u.store)["current"])

    def test_invalid_layout(self):
        for name in ["cmi/../../outside.py", "intruder.pth", "cmi/Features./a.py", "cmi\\evil.py"]:
            self.registry.release("1.7.0", name)
            with self.assertRaises(ValueError):
                self.u.install(self.u.inspect()["token"])
        self.assertIsNone(state(self.u.store)["current"])
        self.assertFalse((self.root / "outside.py").exists())

    def test_promotion_and_rollback(self):
        plan = self.u.inspect()
        self.assertEqual(self.registry.downloads, 0)
        info = self.u.install(plan["token"])
        self.assertEqual(info["running"], BASE)
        self.assertEqual(info["target"], "1.7.0")
        self.assertEqual(resolve(self.u.store, state(self.u.store)["current"])[0], "1.7.0")
        with self.assertRaises(ValueError):
            self.u.rollback("1.1.9")
        self.assertEqual(self.u.rollback("1.7.0")["target"], BASE)

    def test_corrupt_install(self):
        self.u.install(self.u.inspect()["token"])
        selected = state(self.u.store)["current"]
        (self.u.store / selected["digest"] / "cmi/server.py").write_text("changed")
        with self.assertRaises(ValueError):
            resolve(self.u.store, selected)

    def test_optional_extra_allowed_while_changed_core_dep_rejected(self):
        self.registry.release(
            "1.7.0",
            requires=("keyring>=25,<26 ; sys_platform != 'win32' and extra == 'secure-store'",),
        )
        info = self.u.install(self.u.inspect()["token"])
        self.assertEqual(info["target"], "1.7.0")
        self.u.rollback("1.7.0")
        for bad in (
            "keyring>=25,<26 ; extra == 'secure-store' or sys_platform == 'win32'",
            "nonexistent-pkg==1.0.0",
        ):
            self.registry.release("1.8.0", requires=(bad,))
            with self.assertRaises(ValueError):
                self.u.install(self.u.inspect()["token"])

    def test_http(self):
        url = "http://127.0.0.1:45678"
        with patch("cmi.server.Updater", return_value=self.u):
            api = create(self.root, url, "test")
        with TestClient(api, base_url=url) as c:
            c.headers.update({"Origin": url, "x-cmi": "1"})
            path = "/api/updates/"
            self.assertEqual(c.post(path + "check").status_code, 401)
            c.post("/unlock", content="test")
            self.assertEqual(c.post(path + "install", json={"url": "other"}).status_code, 422)
            token = c.post(path + "check").json()["token"]
            self.assertEqual(
                c.post(path + "install", json={"token": token}).json()["target"], "1.7.0"
            )
            self.assertEqual(
                c.post(path + "rollback", json={"target": "1.7.0"}).json()["target"], BASE
            )
            self.assertEqual(c.get("/api/state").json()["run"], "demo")


class Codex(unittest.TestCase):
    def run_fake(self, view, auth="Logged in using ChatGPT", **options):
        calls = []

        def fake(args, **kw):
            calls.append(args)
            if args[1] == "login":
                return SimpleNamespace(returncode=0, stdout="", stderr=auth)
            if options:
                self.assertEqual(args[args.index("-m") + 1], options["model"])
                self.assertIn("model_reasoning_effort="+options["effort"], args)
            else:
                self.assertNotIn("-m", args)
                self.assertFalse(any("model_reasoning_effort" in a for a in args))
            self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
            self.assertIn("--ephemeral", args)
            self.assertNotIn("OPENAI_API_KEY", kw["env"])
            lines = [
                dict(type="item.completed", item=dict(type="agent_message", text=json.dumps(view))),
                dict(type="turn.completed"),
            ]
            return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, lines)))

        with (
            patch("cmi.assistant.exe", return_value="mock"),
            patch("subprocess.run", side_effect=fake),
        ):
            return design("codex", "migration", **options), len(calls)

    def test_chatgpt_choice(self):
        self.assertEqual(self.run_fake({"view":"matrix"}, model="example-model",effort="high"), (("matrix", None),2))
        self.assertEqual(self.run_fake({"view": "flow"}), (("flow", None), 2))

    def test_unrelated_and_extra_fields(self):
        for obj in [{"view": "stock"}, {"view": "cohort"}, {"view": "flow", "approve": True}]:
            with self.assertRaises(ValueError):
                self.run_fake(obj)

    def test_api_key_not_subscription(self):
        with self.assertRaises(ValueError):
            self.run_fake({"view": "flow"}, "Logged in with API key")
