@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONUTF8=1"
set "PY=.venv-voice\Scripts\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Run Start.bat first, then close Jarvis.
  pause
  exit /b 1
)
set "OPTION="
if /i "%~1"=="--fresh" set "OPTION=--fresh"
if /i "%~1"=="--resume" set "OPTION=--resume"
"%PY%" -m tools.download_ollama %OPTION%
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
