@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -X utf8 -m tools.build_windows %*
) else (
  python -X utf8 -m tools.build_windows %*
)
if not "%errorlevel%"=="0" (
  echo Build failed. Check the messages and docs\WINDOWS.md.
  exit /b 1
)
echo Windows release created in dist.
