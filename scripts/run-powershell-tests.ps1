#Requires -Version 5.1
<#
.SYNOPSIS
  Run Pester suites under tests/powershell (Ubuntu pwsh 7 or Windows PowerShell 5.1).

.NOTES
  windows-latest ships Pester 3.4; suites require Pester 5+.
  Install or reuse Pester >=5.0.0 in CurrentUser scope without changing test major.
  Diagnostics stay ASCII-safe for cp1252 consoles.
#>
param(
  [string]$Path = ""
)
$ErrorActionPreference = "Stop"

function Write-AsciiHost {
  param([string]$Message)
  $safe = [string]$Message
  try {
    $bytes = [System.Text.Encoding]::GetEncoding(1252).GetBytes($safe)
    $safe = [System.Text.Encoding]::GetEncoding(1252).GetString($bytes)
  } catch { }
  Write-Host $safe
}

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$TestsRoot = Join-Path $RepoRoot "tests/powershell"
if (-not $Path) { $Path = $TestsRoot }

# Windows PowerShell 5.1 defaults Get-Content to ANSI (cp1252); suites and
# product scripts are UTF-8 (with BOM). Force UTF8 so Cyrillic matchers work.
if ($PSVersionTable.PSVersion.Major -lt 6) {
  if ($null -eq $PSDefaultParameterValues) {
    $PSDefaultParameterValues = @{}
  }
  $PSDefaultParameterValues['Get-Content:Encoding'] = 'UTF8'
}

# Prefer TLS 1.2 for Install-Module on older Windows PowerShell 5.1 images.
try {
  [Net.ServicePointManager]::SecurityProtocol = `
    [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { }

$pester5 = Get-Module -ListAvailable -Name Pester |
  Where-Object { $_.Version -ge [version]"5.0.0" } |
  Sort-Object Version -Descending |
  Select-Object -First 1

if ($null -eq $pester5) {
  Write-AsciiHost "Installing Pester 5+ (CurrentUser)..."
  $nuget = Get-PackageProvider -Name NuGet -ErrorAction SilentlyContinue
  if ($null -eq $nuget -or $nuget.Version -lt [version]"2.8.5.201") {
    Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Force -Scope CurrentUser | Out-Null
  }
  Install-Module Pester -MinimumVersion 5.0.0 -Force -SkipPublisherCheck -Scope CurrentUser
  $pester5 = Get-Module -ListAvailable -Name Pester |
    Where-Object { $_.Version -ge [version]"5.0.0" } |
    Sort-Object Version -Descending |
    Select-Object -First 1
}

if ($null -eq $pester5) {
  throw "Pester 5+ is required but was not installed"
}

Write-AsciiHost ("Using Pester {0} from {1}" -f $pester5.Version, $pester5.ModuleBase)
# Explicit manifest path avoids accidentally loading the inbox Pester 3.4 on Windows.
$pesterManifest = Join-Path $pester5.ModuleBase "Pester.psd1"
if (-not (Test-Path -LiteralPath $pesterManifest)) {
  throw ("Pester.psd1 missing under {0}" -f $pester5.ModuleBase)
}
Import-Module -Name $pesterManifest -Force

$cfg = New-PesterConfiguration
$cfg.Run.Path = $Path
$cfg.Run.Exit = $true
$cfg.Output.Verbosity = "Detailed"
Invoke-Pester -Configuration $cfg
