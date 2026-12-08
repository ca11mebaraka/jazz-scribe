#Requires -Version 5.1
<#
.SYNOPSIS
  PR smoke: package-windows.ps1 -PackageKind logic on a tiny fake layout (no -SkipLogic),
  then real gate_logic_fingerprint.py match + negative drift (exit 1).

.NOTES
  Does not download a previous release. ASCII-safe diagnostics for cp1252.
#>
param(
  [string]$WorkDir = ""
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

function Write-AsciiHost {
  param([string]$Message)
  Write-Host ([string]$Message)
}

if ([string]::IsNullOrWhiteSpace($WorkDir)) {
  $WorkDir = Join-Path $Root "dist\ci-pr-logic-gate"
}
if (Test-Path -LiteralPath $WorkDir) {
  Remove-Item -LiteralPath $WorkDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

function New-FakeLayout {
  param(
    [string]$Dir,
    [string]$Version,
    [byte[]]$PyPayload,
    [string]$Code
  )
  $py = Join-Path $Dir "runtime\python"
  $node = Join-Path $Dir "runtime\node"
  $bridge = Join-Path $Dir "bridge\browser"
  $scripts = Join-Path $Dir "scripts"
  $pkg = Join-Path $py "Lib\site-packages\jazz_scribe"
  New-Item -ItemType Directory -Force -Path $py, $node, $bridge, $scripts, $pkg | Out-Null
  [System.IO.File]::WriteAllBytes((Join-Path $py "python.exe"), $PyPayload)
  [System.IO.File]::WriteAllBytes((Join-Path $node "node.exe"), [byte[]](110, 111, 100, 101))
  Set-Content -Path (Join-Path $pkg "app.py") -Value $Code -Encoding ASCII
  Set-Content -Path (Join-Path $Dir "jazz-scribe.cmd") -Value "@echo off" -Encoding ASCII
  Set-Content -Path (Join-Path $Dir "VERSION") -Value $Version -Encoding ASCII -NoNewline
  Set-Content -Path (Join-Path $bridge "join_host.bundle.js") -Value $Code -Encoding ASCII
  Set-Content -Path (Join-Path $scripts "update-jazz-scribe.ps1") -Value "#Requires -Version 5.1" -Encoding ASCII
}

$baseDir = Join-Path $WorkDir "base-layout"
$curDir = Join-Path $WorkDir "current-layout"
New-FakeLayout -Dir $baseDir -Version "0.1.28" -PyPayload ([byte[]](80, 89, 82, 84)) -Code "base`n"
New-FakeLayout -Dir $curDir -Version "0.1.29" -PyPayload ([byte[]](80, 89, 82, 84)) -Code "newer logic`n"

# Full zip for fingerprint-from-zip path used by PackageKind=logic.
# IMPORTANT: this synthetic zip is NOT a portable build (python.exe is a 4-byte stub).
# It must never be left in dist/ where the zip-smoke step globs for a real build —
# a stale stub there makes 'Verify packaged zip self-check' fail on "not a valid
# application for this OS platform". Written to the isolated work dir instead.
$fullZip = Join-Path $WorkDir "synthetic-full-0.1.29-win-x64.zip"
if (Test-Path -LiteralPath $fullZip) { Remove-Item -LiteralPath $fullZip -Force }
Compress-Archive -Path (Join-Path $curDir "*") -DestinationPath $fullZip -Force
Write-AsciiHost ("Wrote synthetic full zip: {0}" -f $fullZip)

# Read packager version from pyproject — PackageKind=logic uses that for zip names.
# Override OutDir to synthetic current layout. Explicit LogicBase* avoids git-tag throw.
# Intentionally NO -SkipLogic (regression: LogicBaseVersion must not run before PackageKind).
Write-AsciiHost "Invoking package-windows.ps1 -PackageKind logic (no -SkipLogic)..."
& (Join-Path $Root "scripts\package-windows.ps1") `
  -OutDir $curDir `
  -PackageKind logic `
  -LogicBaseVersion "0.1.28" `
  -LogicBaseDir $baseDir `
  -SkipBrowser `
  -SkipGigaAM
if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) {
  throw "package-windows.ps1 PackageKind=logic failed (exit=$LASTEXITCODE)"
}

$hostPy = Get-Command python -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if ([string]::IsNullOrWhiteSpace($hostPy)) {
  $hostPy = (Get-Command python3 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
}
if ([string]::IsNullOrWhiteSpace($hostPy)) {
  throw "python not found for gate smoke"
}

Write-AsciiHost "Running Python O4 match + negative drift smoke..."
& $hostPy (Join-Path $Root "scripts\ci_pr_logic_gate_smoke.py") --work-dir (Join-Path $WorkDir "py-gate")
if ($LASTEXITCODE -ne 0) {
  throw "ci_pr_logic_gate_smoke.py failed (exit=$LASTEXITCODE)"
}
Write-AsciiHost "ci_pr_package_logic_smoke PASS"
