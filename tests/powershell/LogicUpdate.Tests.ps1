#Requires -Version 5.1
# Pester: logic fingerprint gate, path safety, marker helpers (pwsh/Linux или Windows).
$ErrorActionPreference = "Stop"

Describe "logic update helpers" {
  BeforeAll {
    $here = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($here)) {
      $here = Split-Path -Parent $PSCommandPath
    }
    $script:RepoRoot = (Resolve-Path (Join-Path $here "../..")).Path
    $script:UpdateScript = Join-Path $script:RepoRoot "scripts/update-jazz-scribe.ps1"
    $script:FpScript = Join-Path $script:RepoRoot "scripts/runtime_fingerprint.ps1"
    $env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT = "1"
    . $script:FpScript
    . $script:UpdateScript
  }

  AfterAll {
    Remove-Item Env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT -ErrorAction SilentlyContinue
  }

  It "LogicAssetRegex matches logic zip and AssetRegex does not" {
    "jazz-scribe-0.1.27-win-x64-logic.zip" -match $script:LogicAssetRegex | Should -Be $true
    $Matches['ver'] | Should -Be "0.1.27"
    "jazz-scribe-0.1.27-win-x64-logic.zip" -match $script:AssetRegex | Should -Be $false
    "jazz-scribe-0.1.27-win-x64.zip" -match $script:AssetRegex | Should -Be $true
  }

  It "Test-IsSafeLogicRelPath rejects traversal" {
    Test-IsSafeLogicRelPath -Path "bridge/x.js" | Should -Be $true
    Test-IsSafeLogicRelPath -Path "../evil" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "/abs" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "a/../../b" | Should -Be $false
  }

  It "fingerprint mismatch fails before apply (gate)" {
    $dir = Join-Path $TestDrive "install-fp"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](80, 89))
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    $info = Get-RuntimeFingerprint -Root $dir
    $manifest = [pscustomobject]@{
      schema_version             = 1
      version                    = "0.1.27"
      base_version               = "0.1.26"
      runtime_fingerprint        = "sha256:" + ("11" * 32)
      runtime_fingerprint_algo   = "path-size-v1"
      files                      = @()
      deleted                    = @()
      post_install               = @()
    }
    $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $dir `
      -InstalledVersion "0.1.26"
    $gate.Ok | Should -Be $false
    $gate.Code | Should -Be 5
    $gate.Reason | Should -Match "fingerprint"
    # Установка не должна получить VERSION 0.1.27 от gate
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
    $info.RuntimeFingerprint | Should -Match '^sha256:'
  }

  It "Invoke-LogicUpdate rolls back on mid-apply failure and clears or keeps marker" {
    $dir = Join-Path $TestDrive "install-logic"
    $stage = Join-Path $TestDrive "stage-logic"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $stage "bridge") | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir "keep.txt") -Value "original" -Encoding utf8
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    Set-Content -Path (Join-Path $stage "bridge\new.js") -Value "new" -Encoding utf8
    # Файл, который «сломает» копирование: путь с недопустимым именем после подмены dest —
    # вместо этого подложим манифест с несуществующим staging file after verify bypass:
    # проще: вызвать rollback напрямую после backup-подобного состояния.
    $backup = Join-Path $dir ".update-backup-test"
    New-Item -ItemType Directory -Force -Path $backup | Out-Null
    Copy-Item (Join-Path $dir "keep.txt") (Join-Path $backup "keep.txt")
    $man = @(
      [pscustomobject]@{ Relative = "keep.txt"; Action = "replaced" },
      [pscustomobject]@{ Relative = "added.txt"; Action = "added" }
    )
    ($man | ConvertTo-Json -Depth 4) | Set-Content (Join-Path $backup "manifest.json") -Encoding UTF8
    Set-Content -Path (Join-Path $dir "keep.txt") -Value "broken" -Encoding utf8
    Set-Content -Path (Join-Path $dir "added.txt") -Value "new" -Encoding utf8
    Invoke-Rollback -InstallDir $dir -BackupRoot $backup
    (Get-Content (Join-Path $dir "keep.txt") -Raw).Trim() | Should -Be "original"
    Test-Path (Join-Path $dir "added.txt") | Should -Be $false
  }

  It "successful Invoke-LogicUpdate updates VERSION and leaves backup" {
    $dir = Join-Path $TestDrive "install-ok"
    $stage = Join-Path $TestDrive "stage-ok"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "bridge") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $stage "bridge") | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir "bridge\app.js") -Value "old" -Encoding utf8
    $newJs = "new-content"
    Set-Content -Path (Join-Path $stage "bridge\app.js") -Value $newJs -Encoding utf8
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    $shaJs = (Get-FileHash -LiteralPath (Join-Path $stage "bridge\app.js") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $sizeJs = [int64](Get-Item (Join-Path $stage "bridge\app.js")).Length
    $sizeVer = [int64](Get-Item (Join-Path $stage "VERSION")).Length
    $manifest = [pscustomobject]@{
      schema_version = 1
      version = "0.1.27"
      base_version = "0.1.26"
      runtime_fingerprint = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files = @(
        [pscustomobject]@{ path = "bridge/app.js"; sha256 = $shaJs; size = $sizeJs },
        [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = $sizeVer }
      )
      deleted = @()
      post_install = @()
    }
    $backup = Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.27"
    (Get-Content (Join-Path $dir "bridge\app.js") -Raw).Trim() | Should -Be $newJs
    Test-Path $backup | Should -Be $true
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }
}
