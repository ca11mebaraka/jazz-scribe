# UTF-8 BOM required for Windows PowerShell 5.1 when non-ASCII may appear.
# ASR Stage 1 spike launcher (issue #251). Research-only; does not change product defaults.
#
# Prerequisites (owner Windows 10/11 x64 ~16 GB):
#   1. Python 3.11+ venv
#   2. git clone https://github.com/salute-developers/GigaAM
#   3. pip install torch (CPU OK) onnxruntime onnx_asr soundfile omegaconf hydra-core sentencepiece tqdm
#   4. From jazz-scribe root: pip install -e ".[asr-gigaam]"  (C0 baseline; optional if skipping --skip-prod)
#
# Example:
#   .\scripts\run-asr-stage1-spike.ps1 -GigaamSrc C:\src\GigaAM

[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [string]$GigaamSrc = "",

    [Parameter(Mandatory = $false)]
    [string]$Out = "docs\research\asr-stage1-spike-raw.json",

    [Parameter(Mandatory = $false)]
    [string]$CacheDir = ".cache\asr_stage1",

    [Parameter(Mandatory = $false)]
    [int[]]$IntraOps = @(2, 4, 8),

    [switch]$SkipProd,
    [switch]$Export
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Error "python not found on PATH. Activate a venv with Python 3.11+ first."
}

$env:PYTHONUTF8 = "1"
$parts = @("$RepoRoot\src")
if ($GigaamSrc -and (Test-Path -LiteralPath $GigaamSrc)) {
    $parts = @((Resolve-Path -LiteralPath $GigaamSrc).Path) + $parts
}
elseif ($GigaamSrc) {
    Write-Error "GigaamSrc not found: $GigaamSrc"
}
else {
    Write-Warning "GigaamSrc not set — official to_onnx / infer_onnx need git GigaAM on PYTHONPATH."
}
if ($env:PYTHONPATH) {
    $parts += $env:PYTHONPATH
}
$env:PYTHONPATH = ($parts -join ";")

$argsList = @(
    "scripts\spike_asr_stage1_bench.py",
    "--out", $Out,
    "--cache-dir", $CacheDir,
    "--intra-ops"
) + ($IntraOps | ForEach-Object { "$_" })

if ($GigaamSrc) {
    $argsList += @("--gigaam-src", $GigaamSrc)
}
if ($SkipProd) { $argsList += "--skip-prod" }
if ($Export) { $argsList += "--export" }

Write-Host "PYTHONPATH=$($env:PYTHONPATH)"
Write-Host "Running: python $($argsList -join ' ')"
& python @argsList
exit $LASTEXITCODE
