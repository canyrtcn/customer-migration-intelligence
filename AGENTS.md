# Installing Customer Migration Intelligence for a user

Use this guide when asked to install, repair, verify, or start CMI. A normal install ends with the bundled demo running in the user's browser. Execute the steps that apply to the machine and report what you actually verified.

## 1. Locate the project and check prerequisites

1. Use the existing checkout if it contains `pyproject.toml`, `cmi/server.py`, `cmi/static/index.html`, and `tests/installed.py`. Work from its root, including when its path contains spaces. Leave edits, branches, and existing data in place.
2. If the user has no checkout, use their authorized GitHub session to clone `https://github.com/canyrtcn/customer-migration-intelligence.git` into a new directory. With authenticated GitHub CLI, `gh repo clone canyrtcn/customer-migration-intelligence` also works. If Git is missing, install it through the system package manager where authorized or use the repository's authenticated source ZIP. If access is missing, have the user sign in through GitHub's own interface. Keep credentials and one-time links out of messages, logs, and repository files.
3. Check OS, CPU architecture, available disk space, the user's install location and budget, and whether CMI is already running. Reuse the user's existing `CMI_HOME` if specified. Avoid starting a second server against the same workspace.
4. Look for a working `.venv` with Python 3.13. Check its version with the exact interpreter path in the table below. Reuse a compatible environment. If it is incompatible or belongs to another project, keep it intact and use a separate unused directory such as `.venv-cmi`. Substitute that directory in every command, including launch.

| Platform | Interpreter in the default environment |
|---|---|
| Windows PowerShell | `.\.venv\Scripts\python.exe` |
| macOS or Linux | `.venv/bin/python` |

The app includes its web build and two sample datasets. Standard setup requires no Node.js, npm, Docker, API keys, provider CLIs, local models, external database, or UCI download. Use the dependencies in [pyproject.toml](pyproject.toml). Keep the installation isolated from global Python packages.

## 2. Install only what is missing

Use one route. Prefer an existing `uv` installation. If Python 3.13 and pip are already available, the pip route avoids installing an extra tool.

**If both are missing**, install [uv](https://docs.astral.sh/uv/getting-started/installation/) using an authorized package manager or the official user-level installer. On Windows with WinGet use `winget install --id=astral-sh.uv -e`. With Homebrew use `brew install uv`. Recheck `uv --version` after refreshing the shell path. Stay within the user's permissions. If a system change or sign-in needs the user, report the specific step.

### Route A · uv

Create the environment only if it does not exist. [uv can download Python 3.13](https://docs.astral.sh/uv/concepts/python-versions/) when needed.

```sh
uv venv --python 3.13 .venv
uv pip install --no-cache --python .venv .
uv pip check --python .venv
```

### Route B · Python 3.13 and pip

Create the environment only if it does not exist. If the user already has a compatible installation of this revision, start with the checks in step 3.

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-cache-dir .
.\.venv\Scripts\python.exe -m pip check
```

**macOS or Linux**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir .
.venv/bin/python -m pip check
```

Install the package from the project root with the trailing dot. The installed-package check imports it outside the checkout. An editable install pointing into this tree cannot pass that check.

## 3. Verify the installation

Run the matching command from the repository root. [The smoke test](tests/installed.py) creates a temporary workspace, starts the installed app, checks the web assets and session authorization, reads the demo and MCP snapshot, verifies the BI export, and stops its own server. Live model calls are disabled for the test.

| Platform | Command |
|---|---|
| Windows PowerShell | `.\.venv\Scripts\python.exe tests\installed.py` |
| macOS or Linux | `.venv/bin/python tests/installed.py` |

Require exit code zero and a success message ending in `BI package OK` before declaring the install verified. If it fails, diagnose the first failing step, fix it within scope, and rerun the affected check. Typical causes include an unsupported Python version, a different interpreter on PATH, and missing compiled assets. Preserve the version pins. If the source tree is incomplete, restore the matching distribution from the authorized repository.

## 4. Start and hand over

Use the user's terminal or an environment that keeps the server alive after handoff. Start with the bundled data. Leave model credentials and external connections unconfigured unless the user requests them. No provider call is part of verification.

**Windows PowerShell** using the default environment

```powershell
.\Start-CMI.cmd
```

For an alternate environment, set `$env:CMI_HOME` to the absolute path of the project's `.local` directory if the variable is unset, then run `.\.venv-cmi\Scripts\python.exe -m cmi.server`.

**macOS or Linux**

```sh
CMI_HOME="${CMI_HOME:-$PWD/.local}" .venv/bin/python -m cmi.server
```

Confirm that the dashboard loads when the browser is available. A fresh workspace opens **Synthetic cards** in English. Selecting **TR** changes the label to **Sentetik kart** and saves the language for that workspace. An existing workspace may open its last data version. Preserve it. On a headless machine, run with `--no-browser` in the user's own terminal and let them open the single-use loopback URL. Keep the service bound to loopback.

Report the installation path, Python and CMI versions, dependency check, smoke-test result, browser status, and the exact restart command. Explain that **Ctrl+C** in the server terminal stops the app. If the agent cannot keep a process running, give the tested launch command and state that the user must start it in their own terminal.

## Optional setup on request

- **Frontend development** · Use Node.js 24 and npm. In `web/`, run `npm ci --no-audit --no-fund`, `npm run check`, and `npm run build`. Reinstall the project from its root after rebuilding the interface. The browser checks in [the verification workflow](.github/workflows/verify.yml) also need Chrome.
- **Release updates** · Use GitHub CLI with read access to the private repository. Verify the repository with `gh repo view canyrtcn/customer-migration-intelligence --json visibility`. Let the user approve any update inside the application.
- **AI and data sources** · Configure only the provider or connector the user names. Keep sign-in interactive. In AI settings, save a key to the OS-protected store when the user requests it. On macOS and Linux the optional `secure-store` extra requires an available Keychain or Secret Service. Keep real keys out of project files, logs and handoff instructions. A successful demo launch does not verify a live provider.
