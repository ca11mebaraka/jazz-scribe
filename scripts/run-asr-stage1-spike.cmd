@echo off
REM ASCII-only launcher for cmd.exe. Prefer run-asr-stage1-spike.ps1 for full options.
REM Usage: scripts\run-asr-stage1-spike.cmd C:\src\GigaAM

setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set "GIGAAM_SRC=%~1"
if "%GIGAAM_SRC%"=="" (
  echo WARNING: pass GigaAM clone path as arg1 for official to_onnx
  set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
) else (
  set "PYTHONPATH=%GIGAAM_SRC%;%CD%\src;%PYTHONPATH%"
)

if "%GIGAAM_SRC%"=="" (
  python scripts\spike_asr_stage1_bench.py --out docs\research\asr-stage1-spike-raw.json --cache-dir .cache\asr_stage1
) else (
  python scripts\spike_asr_stage1_bench.py --out docs\research\asr-stage1-spike-raw.json --cache-dir .cache\asr_stage1 --gigaam-src "%GIGAAM_SRC%"
)
exit /b %ERRORLEVEL%
