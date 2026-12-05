# Soft mypy baseline for core modules (Round 8). Windows CI companion.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Modules = @(
  "src/jazz_scribe/meeting_store.py",
  "src/jazz_scribe/settings.py",
  "src/jazz_scribe/logging_setup.py",
  "src/jazz_scribe/asr/config.py",
  "src/jazz_scribe/llm/config.py",
  "src/jazz_scribe/llm/schema.py",
  "src/jazz_scribe/cli.py"
)
python -m mypy --config-file pyproject.toml @Modules
exit $LASTEXITCODE
