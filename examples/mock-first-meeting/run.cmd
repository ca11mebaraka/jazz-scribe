@echo off
REM Offline newbie mock for portable Windows (jazz-scribe.cmd in PATH / cwd).
setlocal
set "HERE=%~dp0"
set "OUT=%HERE%out"
set "MEETINGS=%OUT%\meetings"
set "MID=mock-first"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%MEETINGS%" 2>nul

REM Prefer portable launcher when present in install root (two levels up from examples\...).
set "LAUNCHER=%HERE%..\..\jazz-scribe.cmd"
if not exist "%LAUNCHER%" set "LAUNCHER=jazz-scribe.cmd"

call "%LAUNCHER%" doctor --no-network --min-free-mb 0.001
if errorlevel 1 exit /b 1
call "%LAUNCHER%" simulate --asr mock --meetings-root "%MEETINGS%" --meeting-id %MID% --protocol none
if errorlevel 1 exit /b 1
call "%LAUNCHER%" protocol "%MEETINGS%\%MID%" --provider none
if errorlevel 1 exit /b 1
call "%LAUNCHER%" meetings list --meetings-root "%MEETINGS%"
echo OK: artifacts in %MEETINGS%\%MID%
endlocal
