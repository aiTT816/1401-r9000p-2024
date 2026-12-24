@echo off
rem Double-click me. ASCII only on purpose: cmd.exe misreads UTF-8 batch files.
rem Extract the whole zip to a short English path first, e.g. C:\1401-oneclick-R9000P2024
rem Do NOT double-click inside the zip preview.
chcp 65001 >nul
setlocal
if not exist "%~dp0preflight.ps1" (
  echo [STOP] preflight.ps1 not found next to this .bat. Re-extract the whole zip to C:\1401-oneclick-R9000P2024
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0preflight.ps1"
set "RC=%ERRORLEVEL%"
if "%RC%"=="4" (
  echo Cancelled. Nothing was changed.
  exit /b 4
)
if not "%RC%"=="0" (
  echo.
  echo [STOP] Preflight did NOT pass. Read the Chinese message above, fix it, double-click again.
)
exit /b %RC%
