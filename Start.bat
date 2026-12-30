@echo off
setlocal
cd /d "%~dp0" || goto fail
set "PYTHONHOME="
set "PYTHONPATH="
if exist ".venv\Scripts\python.exe" goto ready
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 -V >nul 2>nul
if errorlevel 1 goto anypy
py -3.12 -m venv .venv
if errorlevel 1 goto fail
goto ready
:anypy
py -3 -m venv .venv
if errorlevel 1 goto fail
goto ready
:fallback
python -m venv .venv
if errorlevel 1 goto fail
:ready
".venv\Scripts\python.exe" -c "import sys,struct;sys.exit(not ((3,10)<=sys.version_info[:2]<=(3,14) and struct.calcsize('P')==8))"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -c "import pathlib,sys;sys.exit(not pathlib.Path('.venv/installed').is_file() or pathlib.Path('.venv/installed').read_bytes()!=pathlib.Path('requirements.txt').read_bytes())"
if errorlevel 1 goto install
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication"
if not errorlevel 1 goto run
:install
echo Installing the desktop UI in a private virtual environment...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
copy /y "requirements.txt" ".venv\installed" >nul
:run
".venv\Scripts\python.exe" -c "from jarvis.ui import Window"
if errorlevel 1 goto fail
if /i "%~1"=="--debug" goto debug
if /i "%~1"=="--background" goto background
start "" ".venv\Scripts\pythonw.exe" "main.py" --open
exit /b 0
:background
start "" ".venv\Scripts\pythonw.exe" "main.py"
exit /b 0
:debug
".venv\Scripts\python.exe" -X utf8 -X faulthandler "main.py" --open
exit /b %errorlevel%
:fail
echo Setup failed. Use 64-bit Python 3.12 from python.org and check your connection.
echo See README.md for diagnostics.
pause
exit /b 1
