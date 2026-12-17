@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.13 and the CMI environment are required. See README.md.
  pause
  exit /b 1
)
if not defined CMI_HOME set "CMI_HOME=%CD%\.local"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
echo CMI - Local workspace. Close this window or use Ctrl+C to stop.
".venv\Scripts\python.exe" -m cmi.server %*
if errorlevel 1 (
  echo CMI could not start. Check for another instance and see README.md.
  pause
  exit /b 1
)
endlocal
