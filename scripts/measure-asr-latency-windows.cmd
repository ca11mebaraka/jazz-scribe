@echo off
setlocal EnableExtensions
REM Double-click / cmd wrapper for ASR latency matrix (issue #55). No admin.
REM ASCII-only: cmd.exe OEM/ANSI on RU Windows.
cd /d "%~dp0\.."

set "PS1=%~dp0measure-asr-latency-windows.ps1"
if not exist "%PS1%" (
  echo [error] measure-asr-latency-windows.ps1 not found next to this wrapper.
  exit /b 1
)

set "PSEXE="
where pwsh >nul 2>&1 && set "PSEXE=pwsh"
if not defined PSEXE set "PSEXE=powershell"

"%PSEXE%" -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "ERR=%ERRORLEVEL%"
exit /b %ERR%
