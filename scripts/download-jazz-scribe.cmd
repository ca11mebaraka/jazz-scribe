@echo off
setlocal EnableExtensions
REM ---------------------------------------------------------------------------
REM  jazz-scribe: скачать свежий релиз с GitHub и распаковать.
REM
REM  Первичная установка без прав администратора и без внешних утилит:
REM  используется встроенный Windows PowerShell 5.1 (или pwsh, если он в PATH).
REM
REM  Запуск: двойной клик, либо из консоли с параметрами:
REM     download-jazz-scribe.cmd -Version 0.1.22
REM     download-jazz-scribe.cmd -InstallDir D:\Apps\jazz-scribe
REM     download-jazz-scribe.cmd -DryRun
REM  Параметры передаются как есть в download-jazz-scribe.ps1.
REM
REM  Обновление УЖЕ установленной копии делает scripts\update-jazz-scribe.cmd
REM  внутри папки приложения — он сохраняет .env и meetings.
REM ---------------------------------------------------------------------------
cd /d "%~dp0"

set "PS1=%~dp0download-jazz-scribe.ps1"
if not exist "%PS1%" (
  echo [error] Не найден download-jazz-scribe.ps1 рядом с этой обёрткой.
  echo [error] Скачайте оба файла в одну папку.
  exit /b 1
)

set "PSEXE="
where pwsh >nul 2>&1 && set "PSEXE=pwsh"
if not defined PSEXE set "PSEXE=powershell"

"%PSEXE%" -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "ERR=%ERRORLEVEL%"

REM Пауза при двойном клике, чтобы окно не закрылось до прочтения.
if "%~1"=="" if not defined JAZZ_SCRIBE_DOWNLOAD_NO_PAUSE (
  echo.
  pause
)

exit /b %ERR%
