@echo off
setlocal
cd /d "%~dp0" || goto fail
set "PYTHONHOME="
set "PYTHONPATH="
if not exist ".venv\Scripts\python.exe" (
  echo Run Start.bat once, then close Jarvis before installing.
  goto fail
)
echo JARVIS - optional vision tools
echo Close Jarvis. No screenshots, camera access or browser launches during setup.
echo 1   Persian and English OCR
echo 2   Camera photo
echo 3   Read public pages with Playwright and installed Edge or Chrome
echo 4   All three
echo Q   Cancel
choice /C 1234Q /N /M "Choose 1-4 or Q: "
set "MODE=%errorlevel%"
if "%MODE%"=="5" exit /b 0
if not exist ".venv-vision\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m venv .venv-vision
  if errorlevel 1 goto fail
  if not exist ".venv-vision\Scripts\python.exe" goto fail
)
".venv-vision\Scripts\python.exe" -m tools.setup_vision "%MODE%"
if not "%errorlevel%"=="0" goto fail
pause
exit /b 0
:fail
echo Setup stopped. See docs/VISION.md. Run this file again to resume.
pause
exit /b 1
