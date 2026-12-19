@echo off
setlocal
cd /d "%~dp0" || goto fail
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONUTF8=1"
if not exist ".venv-voice\Scripts\python.exe" (
  py -3.12 -m venv .venv-voice
  if errorlevel 1 goto fail
)
".venv-voice\Scripts\python.exe" -m tools.setup_voice
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Voice setup did not finish. Use Python 3.12 x64 and see docs\VOICE.md.
echo Your existing text installation is separate.
pause
exit /b 1
