@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto fail
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONUTF8=1"
set "VOICE=.venv-voice\Scripts\python.exe"
set "CHECK=import sys,struct;sys.exit(not (sys.version_info[:2]==(3,12) and struct.calcsize('P')==8))"
if exist "%VOICE%" goto validate

rem Prefer the interpreter that already runs Jarvis, even with a stale PATH.
set "SELECTOR="
for %%P in (".venv\Scripts\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do (
  if exist "%%~P" (
    set "BASE=%%~P"
    "%%~P" -I -c "%CHECK%" >nul 2>&1 && goto create
  )
)
set "BASE=py.exe"
set "SELECTOR=-3.12"
py.exe -3.12 -I -c "%CHECK%" >nul 2>&1 && goto create
set "BASE=python.exe"
set "SELECTOR="
python.exe -I -c "%CHECK%" >nul 2>&1 && goto create
echo Could not find 64-bit Python 3.12. Check your installation and reopen PowerShell.
goto fail

:create
echo Creating the separate voice environment using "%BASE%" %SELECTOR%
"%BASE%" %SELECTOR% -I -m venv .venv-voice
if errorlevel 1 goto fail
:validate
"%VOICE%" -I -c "%CHECK%" >nul 2>&1 && goto setup
echo The existing .venv-voice cannot run 64-bit Python 3.12.
echo Close Jarvis, rename .venv-voice to a spare name, then retry.
goto fail

:setup
"%VOICE%" -m tools.setup_voice
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Voice setup did not finish. See docs\VOICE.md.
echo Your existing text installation is separate.
pause
exit /b 1
