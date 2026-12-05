#Requires -Version 5.1
<#
.SYNOPSIS
  Run Pester suites under tests/powershell (Ubuntu/Windows CI with pwsh).
#>
param(
  [string]$Path = ""
)
$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$TestsRoot = Join-Path $RepoRoot "tests/powershell"
if (-not $Path) { $Path = $TestsRoot }

if (-not (Get-Module -ListAvailable -Name Pester | Where-Object { $_.Version -ge [version]"5.0.0" })) {
  Write-Host "Installing Pester 5+ (CurrentUser)..."
  Install-Module Pester -MinimumVersion 5.0.0 -Force -SkipPublisherCheck -Scope CurrentUser
}
Import-Module Pester -MinimumVersion 5.0.0

$cfg = New-PesterConfiguration
$cfg.Run.Path = $Path
$cfg.Run.Exit = $true
$cfg.Output.Verbosity = "Detailed"
Invoke-Pester -Configuration $cfg
