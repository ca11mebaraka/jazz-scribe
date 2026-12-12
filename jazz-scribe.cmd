@echo off
setlocal EnableExtensions
REM Primary portable launcher (ADR-0004). No admin. No ExecutionPolicy Bypass.
cd /d "%~dp0"
REM Strip trailing backslash: quoted "%PATH%\" escapes the closing quote on Windows.
set "JAZZ_SCRIBE_HOME=%~dp0"
if "%JAZZ_SCRIBE_HOME:~-1%"=="\" set "JAZZ_SCRIBE_HOME=%JAZZ_SCRIBE_HOME:~0,-1%"
set "PATH=%JAZZ_SCRIBE_HOME%\runtime\python;%JAZZ_SCRIBE_HOME%\runtime\node;%JAZZ_SCRIBE_HOME%\runtime\node\bin;%PATH%"
REM Avoid UnicodeEncodeError on cp1252 consoles (fetch-models / live messages).
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PY="
if exist "%JAZZ_SCRIBE_HOME%\runtime\python\python.exe" set "PY=%JAZZ_SCRIBE_HOME%\runtime\python\python.exe"
if not defined PY if exist "%JAZZ_SCRIBE_HOME%\runtime\python\python" set "PY=%JAZZ_SCRIBE_HOME%\runtime\python\python"
if not defined PY set "PY=python"

if /I "%~1"=="--self-check" (
  "%PY%" -m jazz_scribe self-check --app-home "%JAZZ_SCRIBE_HOME%" %2 %3 %4 %5
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="--fetch-models" (
  "%PY%" -m jazz_scribe fetch-models --app-home "%JAZZ_SCRIBE_HOME%" %2 %3 %4 %5 %6 %7
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="--help" goto :help
if "%~1"=="" goto :help

"%PY%" -m jazz_scribe %*
exit /b %ERRORLEVEL%

:help
echo jazz-scribe portable launcher
echo.
echo   jazz-scribe.cmd --self-check
echo   jazz-scribe.cmd doctor [--no-network] [--json]
echo   jazz-scribe.cmd preflight [--asr auto] [--asr-profile balanced]
echo   jazz-scribe.cmd --fetch-models [--profile fast^|balanced^|quality^|smoke]
echo   jazz-scribe.cmd live [--asr-profile balanced] [--asr-low-memory] [--room-url URL] [--no-ask-url]
echo   jazz-scribe.cmd selftest [--mode offline^|live] [--corpus smoke_ru] [--perfect-hyp] [--room-url URL]
echo   jazz-scribe.cmd selftest-dual-join
echo   jazz-scribe.cmd simulate [options]
echo   jazz-scribe.cmd load-sim [--speakers N]
echo   jazz-scribe.cmd meetings list^|purge [options]
echo   jazz-scribe.cmd serve-ingest [options]
echo   jazz-scribe.cmd protocol [options]
echo   jazz-scribe.cmd llm ollama-install^|ollama-serve^|ollama-stop^|ollama-status^|pull [options]
echo.
echo Help / explain (passed through to Python; not intercepted here):
echo   jazz-scribe.cmd --explain
echo   jazz-scribe.cmd --lang en --explain
echo   jazz-scribe.cmd live --explain --asr-profile
echo   jazz-scribe.cmd --lang en live -h
echo Full option tables: docs\cli-options-ru.md / docs\cli-options-en.md
echo.
echo Secrets via environment / .env only - never commit. See docs\runbook\README.md
exit /b 0
