#Requires -Version 5.1
<#
.SYNOPSIS
  Thin PowerShell 5.1 wrapper for measure_asr_latency_windows.py (issue #55).

.NOTES
  No admin. No null-coalescing or ternary operators. ExecutionPolicy Bypass from .cmd wrapper.
  Does not print secrets. Field Windows host is required for measured=yes.
#>
[CmdletBinding()]
param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$RemainingArgs
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir

# Prefer portable embeddable Python next to jazz-scribe.cmd
$Py = $null
$PortablePy = Join-Path $RepoRoot "runtime\python\python.exe"
if (Test-Path -LiteralPath $PortablePy) {
  $Py = $PortablePy
}
if (-not $Py) {
  $Cmd = Get-Command python -ErrorAction SilentlyContinue
  if ($Cmd) {
    $Py = $Cmd.Source
  }
}
if (-not $Py) {
  Write-Error "python not found (runtime\python\python.exe or PATH)"
  exit 1
}

$PyScript = Join-Path $ScriptDir "measure_asr_latency_windows.py"
if (-not (Test-Path -LiteralPath $PyScript)) {
  Write-Error "measure_asr_latency_windows.py not found: $PyScript"
  exit 1
}

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONPATH = (Join-Path $RepoRoot "src")
if ($env:JAZZ_SCRIBE_HOME -eq $null -or $env:JAZZ_SCRIBE_HOME -eq "") {
  $env:JAZZ_SCRIBE_HOME = $RepoRoot
}

Write-Host "jazz-scribe ASR latency measure (PS wrapper)"
Write-Host "python=$Py"
Write-Host "repo=$RepoRoot"

$ArgList = @($PyScript)
if ($RemainingArgs) {
  foreach ($a in $RemainingArgs) {
    $ArgList += $a
  }
}

& $Py @ArgList
exit $LASTEXITCODE
