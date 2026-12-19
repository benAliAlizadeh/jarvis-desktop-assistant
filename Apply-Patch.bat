@echo off
setlocal
cd /d "%~dp0" || goto fail
if not exist ".venv\Scripts\python.exe" goto fail
echo Close Jarvis completely. Only use a patch from a source you trust.
".venv\Scripts\python.exe" -X utf8 tools\update.py "%~1"
if errorlevel 1 goto failed
pause
exit /b 0
:fail
echo Please run Start.bat once first.
:failed
pause
exit /b 1
