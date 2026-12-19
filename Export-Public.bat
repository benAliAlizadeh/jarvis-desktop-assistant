@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run Start.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 "tools\export_public.py"
set "result=%ERRORLEVEL%"
pause
exit /b %result%
