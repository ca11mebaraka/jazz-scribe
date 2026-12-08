@echo off
setlocal EnableExtensions
REM Thin wrapper: double-click update without admin / without external tools.
REM Uses built-in Windows PowerShell 5.1+ (or pwsh if on PATH).
REM ASCII-only: cmd.exe uses OEM/ANSI; UTF-8 without BOM breaks on RU Windows.
cd /d "%~dp0"

set "PS1=%~dp0update-jazz-scribe.ps1"
if not exist "%PS1%" (
  echo [error] update-jazz-scribe.ps1 not found next to this wrapper.
  exit /b 1
)

set "PSEXE="
where pwsh >nul 2>&1 && set "PSEXE=pwsh"
if not defined PSEXE set "PSEXE=powershell"

"%PSEXE%" -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "ERR=%ERRORLEVEL%"

REM Pause on double-click (no args and interactive console) so the window stays readable.
if "%~1"=="" if not defined JAZZ_SCRIBE_UPDATE_NO_PAUSE (
  echo.
  pause
)

exit /b %ERR%
