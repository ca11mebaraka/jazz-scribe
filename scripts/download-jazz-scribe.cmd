@echo off
setlocal EnableExtensions
REM ---------------------------------------------------------------------------
REM  jazz-scribe: download a fresh GitHub release and unpack it.
REM
REM  First-time install without admin and without external tools:
REM  uses built-in Windows PowerShell 5.1 (or pwsh if on PATH).
REM
REM  ASCII-only on purpose: cmd.exe is OEM/ANSI; UTF-8 Cyrillic without BOM
REM  mojibake on RU Windows, and a UTF-8 BOM breaks "@echo off".
REM
REM  Run: double-click, or from a console with parameters:
REM     download-jazz-scribe.cmd -Version 0.1.22
REM     download-jazz-scribe.cmd -InstallDir D:\Apps\jazz-scribe
REM     download-jazz-scribe.cmd -DryRun
REM  Parameters are forwarded as-is to download-jazz-scribe.ps1.
REM
REM  Updating an ALREADY installed copy: scripts\update-jazz-scribe.cmd
REM  inside the app folder (keeps .env and meetings).
REM ---------------------------------------------------------------------------
cd /d "%~dp0"

set "PS1=%~dp0download-jazz-scribe.ps1"
if not exist "%PS1%" (
  echo [error] download-jazz-scribe.ps1 not found next to this wrapper.
  echo [error] Put both files in the same folder.
  exit /b 1
)

set "PSEXE="
where pwsh >nul 2>&1 && set "PSEXE=pwsh"
if not defined PSEXE set "PSEXE=powershell"

"%PSEXE%" -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "ERR=%ERRORLEVEL%"

REM Pause on double-click so the window stays open long enough to read.
if "%~1"=="" if not defined JAZZ_SCRIBE_DOWNLOAD_NO_PAUSE (
  echo.
  pause
)

exit /b %ERR%
