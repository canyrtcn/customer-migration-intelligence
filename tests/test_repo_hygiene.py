"""Repository hygiene checks: no leaked secrets, tokens, personal PC paths, or missing license."""

import os
import re
import struct
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Explicitly synthetic placeholders used in negative security tests.
ALLOWED_FIXTURES = (
    'example',
    'fakeTestOnly',
    'ghp_secretvalue',
    'fixture-',
)

SECRET_PATTERNS = (
    ('windows_user_path', re.compile(r'[A-Za-z]:[\\/]Users[\\/](?!example\b)[A-Za-z0-9._-]+', re.I)),
    ('macos_user_path', re.compile(r'/Users/(?!example\b)[A-Za-z0-9._-]+')),
    ('linux_home_path', re.compile(r'/home/(?!example\b|runner\b)[A-Za-z0-9._-]+')),
    ('private_key_block', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')),
    ('openai_key', re.compile(r'\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}')),
    ('github_token', re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,})')),
    ('aws_access_key', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('google_api_key', re.compile(r'\bAIza[0-9A-Za-z_-]{20,}')),
    ('slack_token', re.compile(r'\bxox[baprs]-[0-9A-Za-z-]{10,}')),
    ('jwt_token', re.compile(r'\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{10,}')),
)


def repo_files():
    if (ROOT / '.git').exists():
        try:
            out = subprocess.check_output(['git', 'ls-files'], cwd=ROOT, text=True)
            return [ROOT / rel for rel in out.splitlines() if (ROOT / rel).is_file()]
        except (OSError, subprocess.SubprocessError):
            pass
    skip = {'.git', '.venv', '.local', 'node_modules', 'dist', 'build', 'prompts', 'research', '__pycache__'}
    files = []
    for path in ROOT.rglob('*'):
        if path.is_file() and not any(part in skip for part in path.relative_to(ROOT).parts):
            files.append(path)
    return files


def png_text_chunks(raw):
    chunks = []
    pos = 8
    while pos + 8 <= len(raw):
        length, kind = struct.unpack('>I4s', raw[pos:pos + 8])
        if kind in (b'tEXt', b'zTXt', b'iTXt'):
            chunks.append(raw[pos + 8:pos + 8 + length].decode('utf-8', errors='ignore'))
        pos += 12 + length
    return chunks


class RepositoryHygiene(unittest.TestCase):
    def test_no_secrets_api_tokens_or_personal_pc_paths(self):
        findings = []
        os_user = os.environ.get('USERNAME') or os.environ.get('USER') or ''
        user_rx = (
            re.compile(r'(?<![A-Za-z0-9])' + re.escape(os_user) + r'(?![A-Za-z0-9])', re.I)
            if len(os_user) >= 5 and os_user.lower() not in ('runner', 'admin', 'users', 'ubuntu')
            else None
        )
        for path in repo_files():
            rel = path.relative_to(ROOT).as_posix()
            raw = path.read_bytes()
            if path.suffix.lower() == '.png':
                payload = '\n'.join(png_text_chunks(raw))
            else:
                payload = raw.decode('utf-8', errors='ignore')
            for name, rx in SECRET_PATTERNS:
                for match in rx.finditer(payload):
                    token = match.group(0)
                    if any(marker in token for marker in ALLOWED_FIXTURES):
                        continue
                    findings.append(f'{rel}: {name}')
            if user_rx and user_rx.search(payload):
                findings.append(f'{rel}: local_os_username')
        self.assertEqual(findings, [], 'Unexpected secret or local PC path findings: ' + ', '.join(findings))

    def test_license_and_readme_metadata(self):
        license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8')
        self.assertIn('Apache License', license_text)
        self.assertIn('Version 2.0, January 2004', license_text)
        self.assertIn('Copyright 2026 canyrtcn', license_text)
        pyproject = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
        self.assertIn('license = "Apache-2.0"', pyproject)
        self.assertIn('https://github.com/canyrtcn/customer-migration-intelligence', pyproject)
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('> [!WARNING]', readme)
        self.assertIn('Apache--2.0', readme)
        self.assertIn('Platforms-Windows', readme)
        self.assertIn('docs/cmi-harness.png', readme)
        self.assertTrue((ROOT / 'docs' / 'cmi-harness.png').is_file())
