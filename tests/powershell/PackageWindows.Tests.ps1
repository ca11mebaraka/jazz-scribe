#Requires -Version 5.1
# Lightweight checks for scripts/package-windows.ps1 (no full Windows package build).
$ErrorActionPreference = "Stop"

Describe "package-windows.ps1" {
  BeforeAll {
    $here = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($here)) {
      $here = Split-Path -Parent $PSCommandPath
    }
    $script:RepoRoot = (Resolve-Path (Join-Path $here "../..")).Path
    $script:PackageScript = Join-Path $script:RepoRoot "scripts/package-windows.ps1"
    $script:PyProject = Join-Path $script:RepoRoot "pyproject.toml"
  }

  It "exists and documents portable layout dirs" {
    Test-Path $script:PackageScript | Should -Be $true
    $text = Get-Content -Raw -Path $script:PackageScript
    foreach ($dir in @("models", "meetings", "logs", "runtime\python", "runtime\node", "runtime\browser")) {
      $text | Should -Match ([regex]::Escape($dir))
    }
    $text | Should -Match 'VERSION'
    $text | Should -Match 'SkipZip'
    $text | Should -Match 'SkipGigaAM'
  }

  It "parses version from pyproject.toml the same way as the packager" {
    $raw = Get-Content -Raw -Path $script:PyProject
    $Version = "0.0.0"
    if ($raw -match 'version\s*=\s*"([^"]+)"') { $Version = $Matches[1] }
    $Version | Should -Match '^\d+\.\d+\.\d+'
    $scriptText = Get-Content -Raw -Path $script:PackageScript
    $scriptText.Contains('version\s*=\s*"([^"]+)"') | Should -Be $true
    $scriptText | Should -Match 'Join-Path \$OutDir "VERSION"'
  }

  It "creates models/meetings/logs early in the layout (before downloads)" {
    $lines = Get-Content -Path $script:PackageScript
    $idxModels = ($lines | Select-String -Pattern 'Join-Path \$OutDir "models"' | Select-Object -First 1).LineNumber
    $idxMeetings = ($lines | Select-String -Pattern 'Join-Path \$OutDir "meetings"' | Select-Object -First 1).LineNumber
    $idxLogs = ($lines | Select-String -Pattern 'Join-Path \$OutDir "logs"' | Select-Object -First 1).LineNumber
    $idxDownload = ($lines | Select-String -Pattern 'function Get-Url' | Select-Object -First 1).LineNumber
    $idxModels | Should -BeLessThan $idxDownload
    $idxMeetings | Should -BeLessThan $idxDownload
    $idxLogs | Should -BeLessThan $idxDownload
  }

  It "embeds update helpers and preserves user data story in copied updater" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'update-jazz-scribe\.ps1'
    $text | Should -Match 'update-jazz-scribe\.cmd'
  }
}
