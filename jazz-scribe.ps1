# Optional PowerShell launcher. Prefer jazz-scribe.cmd (no ExecutionPolicy dependency).
# Invoke with: powershell -File .\jazz-scribe.ps1 --self-check
$ErrorActionPreference = "Stop"
$HomeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:JAZZ_SCRIBE_HOME = $HomeDir
# Match jazz-scribe.cmd: avoid UnicodeEncodeError on cp1252/cp866 consoles.
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$runtimePy = Join-Path $HomeDir "runtime\python\python.exe"
$runtimeNode = Join-Path $HomeDir "runtime\node"
if (Test-Path $runtimePy) {
  $env:PATH = "$(Join-Path $HomeDir 'runtime\python');$runtimeNode;$env:PATH"
  $Py = $runtimePy
} else {
  $Py = "python"
}
if ($args.Count -ge 1 -and $args[0] -eq "--self-check") {
  & $Py -m jazz_scribe self-check --app-home $HomeDir @args[1..($args.Count)]
  exit $LASTEXITCODE
}
if ($args.Count -ge 1 -and $args[0] -eq "--fetch-models") {
  & $Py -m jazz_scribe fetch-models --app-home $HomeDir @args[1..($args.Count)]
  exit $LASTEXITCODE
}
& $Py -m jazz_scribe @args
exit $LASTEXITCODE
