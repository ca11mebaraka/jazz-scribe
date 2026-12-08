#Requires -Version 5.1
# Pester: logic fingerprint gate, path safety, atomic rollback, auto channel (pwsh/Linux или Windows).
# Не эквивалент Windows PowerShell 5.1 — см. отчёт QA.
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

  It "Test-IsSafeLogicRelPath rejects traversal absolute and drive paths" {
    Test-IsSafeLogicRelPath -Path "bridge/x.js" | Should -Be $true
    Test-IsSafeLogicRelPath -Path "../evil" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "/abs" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "a/../../b" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "C:\Windows\a" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "\\unc\share\x" | Should -Be $false
  }

  It "Resolve-UpdateChannel auto picks logic-candidate or full" {
    $ok = Resolve-UpdateChannel -Mode auto -LogicAssetPresent $true -HasInstall $true -InstalledVersion "0.1.26"
    $ok.Channel | Should -Be "logic-candidate"
    $noLogic = Resolve-UpdateChannel -Mode auto -LogicAssetPresent $false -HasInstall $true -InstalledVersion "0.1.26"
    $noLogic.Channel | Should -Be "full"
    $noVer = Resolve-UpdateChannel -Mode auto -LogicAssetPresent $true -HasInstall $true -InstalledVersion ""
    $noVer.Channel | Should -Be "full"
    $full = Resolve-UpdateChannel -Mode full -LogicAssetPresent $true -HasInstall $true -InstalledVersion "0.1.26"
    $full.Channel | Should -Be "full"
    $logic = Resolve-UpdateChannel -Mode logic -LogicAssetPresent $true -HasInstall $true -InstalledVersion "0.1.26"
    $logic.Channel | Should -Be "logic"
    $missing = Resolve-UpdateChannel -Mode logic -LogicAssetPresent $false -HasInstall $true -InstalledVersion "0.1.26"
    $missing.Channel | Should -Be "none"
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

  It "missing fingerprint twin is documented as exit 4 (not 5 / not skip)" {
    # Не удаляем Function: в suite — ломает последующие It. Контракт в исходнике:
    # нет Get-InstallRuntimeFingerprint → Code=4; mismatch при живой функции → Code=5
    # (см. It "fingerprint mismatch fails before apply").
    $text = Get-Content -Raw -Path $script:UpdateScript
    $text | Should -Match 'нет функции fingerprint \(runtime_fingerprint\.ps1\)'
    $idxMiss = $text.IndexOf('нет функции fingerprint (runtime_fingerprint.ps1)')
    $idxMiss | Should -BeGreaterThan 0
    $window = $text.Substring($idxMiss, [Math]::Min(180, $text.Length - $idxMiss))
    $window | Should -Match 'Code = 4'
    $text | Should -Match 'runtime_fingerprint не совпал'
    $idxMis = $text.IndexOf('runtime_fingerprint не совпал')
    $window2 = $text.Substring($idxMis, [Math]::Min(220, $text.Length - $idxMis))
    $window2 | Should -Match 'Code = 5'
  }

  It "base_version too new for install returns exit code 5" {
    $dir = Join-Path $TestDrive "install-base"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](80, 89))
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.20" -Encoding ASCII
    $fp = (Get-RuntimeFingerprint -Root $dir).RuntimeFingerprint
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = $fp
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @()
      deleted                  = @()
      post_install             = @()
    }
    $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $dir `
      -InstalledVersion "0.1.20"
    $gate.Ok | Should -Be $false
    $gate.Code | Should -Be 5
    $gate.Reason | Should -Match "base_version"
  }

  It "compatible fingerprint and base_version passes gate" {
    $dir = Join-Path $TestDrive "install-ok-gate"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\node") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](80, 89))
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\node\node.exe"), [byte[]](78, 79))
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    $fp = (Get-RuntimeFingerprint -Root $dir).RuntimeFingerprint
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = $fp
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @([pscustomobject]@{ path = "VERSION"; sha256 = ("aa" * 32); size = 1 })
      deleted                  = @()
      post_install             = @()
    }
    $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $dir `
      -InstalledVersion "0.1.26"
    $gate.Ok | Should -Be $true
  }

  It "Invoke-LogicUpdate rejects sha256 mismatch before install writes" {
    $dir = Join-Path $TestDrive "install-sha"
    $stage = Join-Path $TestDrive "stage-sha"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    $sizeVer = [int64](Get-Item (Join-Path $stage "VERSION")).Length
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "VERSION"; sha256 = ("00" * 32); size = $sizeVer }
      )
      deleted                  = @()
      post_install             = @()
    }
    { Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest } |
      Should -Throw -ExpectedMessage "*sha256*"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }

  It "Invoke-LogicUpdate rejects size mismatch before install writes" {
    $dir = Join-Path $TestDrive "install-size"
    $stage = Join-Path $TestDrive "stage-size"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = 9999 }
      )
      deleted                  = @()
      post_install             = @()
    }
    { Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest } |
      Should -Throw -ExpectedMessage "*size*"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
  }

  It "Invoke-LogicUpdate rejects unsafe path in manifest" {
    $dir = Join-Path $TestDrive "install-trav"
    $stage = Join-Path $TestDrive "stage-trav"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "../evil.txt"; sha256 = ("ab" * 32); size = 1 }
      )
      deleted                  = @()
      post_install             = @()
    }
    { Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest } |
      Should -Throw -ExpectedMessage "*небезопас*"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
  }

  It "Invoke-Rollback restores replaced and removes added" {
    $dir = Join-Path $TestDrive "install-logic"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir "keep.txt") -Value "original" -Encoding utf8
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

  It "Invoke-LogicUpdate rolls back on mid-apply failure and clears marker" {
    $dir = Join-Path $TestDrive "install-mid"
    $stage = Join-Path $TestDrive "stage-mid"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    # Файл на месте каталога bridge — Copy-Item bridge/app.js падает после частичного apply.
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir "bridge") -Value "not-a-dir" -Encoding utf8
    Set-Content -Path (Join-Path $dir "keep.txt") -Value "original" -Encoding utf8
    New-Item -ItemType Directory -Force -Path (Join-Path $stage "bridge") | Out-Null
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    Set-Content -Path (Join-Path $stage "keep.txt") -Value "changed" -Encoding utf8
    Set-Content -Path (Join-Path $stage "bridge\app.js") -Value "new" -Encoding utf8
    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaKeep = (Get-FileHash -LiteralPath (Join-Path $stage "keep.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaJs = (Get-FileHash -LiteralPath (Join-Path $stage "bridge\app.js") -Algorithm SHA256).Hash.ToLowerInvariant()
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = [int64](Get-Item (Join-Path $stage "VERSION")).Length }
        [pscustomobject]@{ path = "keep.txt"; sha256 = $shaKeep; size = [int64](Get-Item (Join-Path $stage "keep.txt")).Length }
        [pscustomobject]@{ path = "bridge/app.js"; sha256 = $shaJs; size = [int64](Get-Item (Join-Path $stage "bridge\app.js")).Length }
      )
      deleted                  = @()
      post_install             = @()
    }
    { Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest } |
      Should -Throw
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
    (Get-Content (Join-Path $dir "keep.txt") -Raw).Trim() | Should -Be "original"
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }

  It "Repair-IncompleteUpdate restores from .update-in-progress.json backup" {
    $dir = Join-Path $TestDrive "install-repair"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    Set-Content -Path (Join-Path $dir "keep.txt") -Value "broken" -Encoding utf8
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.27-half" -Encoding ASCII
    # N4: имя backup_root должно быть .update-backup-yyyyMMdd-HHmmss
    $backup = Join-Path $dir ".update-backup-20261207-120000"
    New-Item -ItemType Directory -Force -Path $backup | Out-Null
    Set-Content -Path (Join-Path $backup "keep.txt") -Value "original" -Encoding utf8
    Set-Content -Path (Join-Path $backup "VERSION") -Value "0.1.26" -Encoding ASCII
    $man = @(
      [pscustomobject]@{ Relative = "keep.txt"; Action = "replaced" },
      [pscustomobject]@{ Relative = "VERSION"; Action = "replaced" }
    )
    ($man | ConvertTo-Json -Depth 4) | Set-Content (Join-Path $backup "manifest.json") -Encoding UTF8
    $marker = [ordered]@{
      phase          = "applying"
      mode           = "logic"
      target_version = "0.1.27"
      backup_root    = $backup
      started_utc    = "2026-12-07T00:00:00Z"
      files_total    = 2
      files_applied  = 1
    }
    $enc = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText(
      (Join-Path $dir ".update-in-progress.json"),
      ($marker | ConvertTo-Json -Depth 4),
      $enc
    )
    Repair-IncompleteUpdate -InstallDir $dir
    (Get-Content (Join-Path $dir "keep.txt") -Raw).Trim() | Should -Be "original"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }

  It "successful Invoke-LogicUpdate updates VERSION applies deletes and leaves backup" {
    $dir = Join-Path $TestDrive "install-ok"
    $stage = Join-Path $TestDrive "stage-ok"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "bridge") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $stage "bridge") | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir "bridge\app.js") -Value "old" -Encoding utf8
    Set-Content -Path (Join-Path $dir "bridge\obsolete.js") -Value "gone" -Encoding utf8
    $newJs = "new-content"
    Set-Content -Path (Join-Path $stage "bridge\app.js") -Value $newJs -Encoding utf8
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    $shaJs = (Get-FileHash -LiteralPath (Join-Path $stage "bridge\app.js") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $sizeJs = [int64](Get-Item (Join-Path $stage "bridge\app.js")).Length
    $sizeVer = [int64](Get-Item (Join-Path $stage "VERSION")).Length
    $manifest = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.27"
      base_version             = "0.1.26"
      runtime_fingerprint      = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "bridge/app.js"; sha256 = $shaJs; size = $sizeJs },
        [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = $sizeVer }
      )
      deleted                  = @("bridge/obsolete.js")
      post_install             = @()
    }
    $backup = Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.27"
    (Get-Content (Join-Path $dir "bridge\app.js") -Raw).Trim() | Should -Be $newJs
    Test-Path (Join-Path $dir "bridge\obsolete.js") | Should -Be $false
    Test-Path $backup | Should -Be $true
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }

  It "full updater helpers still preserve user data paths" {
    Test-IsPreservedPath -RelativePath "models/whisper.bin" | Should -Be $true
    Test-IsPreservedPath -RelativePath "meetings/x/transcript.md" | Should -Be $true
    Test-IsPreservedPath -RelativePath "logs/bridge.log" | Should -Be $true
    Test-IsPreservedPath -RelativePath "runtime\browser\chrome.exe" | Should -Be $true
    Test-IsPreservedPath -RelativePath ".env" | Should -Be $true
    Test-IsPreservedPath -RelativePath "jazz-scribe.cmd" | Should -Be $false
  }

  It "B1 Test-IsLogicProtectedPath blocks user data and runtime" {
    Test-IsLogicProtectedPath -RelativePath ".env" | Should -Be $true
    Test-IsLogicProtectedPath -RelativePath "meetings/x.md" | Should -Be $true
    Test-IsLogicProtectedPath -RelativePath "logs/a.log" | Should -Be $true
    Test-IsLogicProtectedPath -RelativePath "models/weights.bin" | Should -Be $true
    Test-IsLogicProtectedPath -RelativePath "runtime/python/python.exe" | Should -Be $true
    Test-IsLogicProtectedPath -RelativePath "bridge/app.js" | Should -Be $false
    Test-IsLogicProtectedPath -RelativePath "runtime/python/Lib/site-packages/jazz_scribe/x.py" | Should -Be $false
  }

  It "B1 Invoke-LogicUpdate rejects protected deleted before writes" {
    $dir = Join-Path $TestDrive "prot-del"
    $stage = Join-Path $TestDrive "prot-del-stage"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "0.1.26" -Encoding ASCII
    Set-Content -Path (Join-Path $dir ".env") -Value "SECRET=1" -Encoding utf8
    Set-Content -Path (Join-Path $stage "VERSION") -Value "0.1.27" -Encoding ASCII
    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $sizeVer = [int64](Get-Item (Join-Path $stage "VERSION")).Length
    $manifest = [pscustomobject]@{
      schema_version = 1
      version = "0.1.27"
      base_version = "0.1.26"
      runtime_fingerprint = "sha256:" + ("aa" * 32)
      runtime_fingerprint_algo = "path-size-v1"
      files = @([pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = $sizeVer })
      deleted = @(".env")
      post_install = @()
    }
    { Invoke-LogicUpdate -InstallDir $dir -StagingRoot $stage -Manifest $manifest } |
      Should -Throw -ExpectedMessage "*защищённый*"
    (Get-Content (Join-Path $dir ".env") -Raw).Trim() | Should -Be "SECRET=1"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.26"
  }

  It "B2 Get-InstallRuntimeFingerprint refuses mismatched RUNTIME_FINGERPRINT file" {
    $dir = Join-Path $TestDrive "fp-trust"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](1, 2, 3))
    $real = Get-RuntimeFingerprint -Root $dir
    $fake = "sha256:" + ("bb" * 32)
    $enc = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText((Join-Path $dir "RUNTIME_FINGERPRINT"), "path-size-v1`n$fake`n", $enc)
    { Get-InstallRuntimeFingerprint -Root $dir } | Should -Throw -ExpectedMessage "*не совпал*"
    # файл не источник истины — после записи корректного маркера пересчёт совпадает
    Write-RuntimeFingerprintFile -Root $dir -Fingerprint $real.RuntimeFingerprint | Out-Null
    (Get-InstallRuntimeFingerprint -Root $dir) | Should -Be $real.RuntimeFingerprint
  }

  It "B2 Get-InstallRuntimeFingerprint returns recomputed when file matches" {
    $dir = Join-Path $TestDrive "fp-ok"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](9, 9))
    $info = Get-RuntimeFingerprint -Root $dir
    Write-RuntimeFingerprintFile -Root $dir -Fingerprint $info.RuntimeFingerprint | Out-Null
    $got = Get-InstallRuntimeFingerprint -Root $dir
    $got | Should -Be $info.RuntimeFingerprint
  }

  It "path-size-v1 sorts paths ordinal (node.exe before node_modules)" {
    # Culture word-sort ignores '_', so node_modules < node.exe and digests diverge
    # from Python/zip canon — must use CompareOrdinal (design §4).
    $dir = Join-Path $TestDrive "fp-ordinal"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\node\node_modules\corepack") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\node\node.exe"), [byte[]](1, 2, 3, 4))
    [System.IO.File]::WriteAllBytes(
      (Join-Path $dir "runtime\node\node_modules\corepack\package.json"),
      [byte[]](5, 6)
    )
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](7))
    $pairs = @(Get-RuntimePathSizePairs -Root $dir)
    $paths = @($pairs | ForEach-Object { $_.Path })
    $paths | Should -Be @(
      "runtime/node/node.exe",
      "runtime/node/node_modules/corepack/package.json",
      "runtime/python/python.exe"
    )
    $info = Get-RuntimeFingerprint -Root $dir
    Write-RuntimeFingerprintFile -Root $dir -Fingerprint $info.RuntimeFingerprint | Out-Null
    (Get-InstallRuntimeFingerprint -Root $dir) | Should -Be $info.RuntimeFingerprint
    # Contrast: ICU Word-sort (typical Linux pwsh) ignores '_', so node_modules < node.exe
    # and culture Sort-Object digests diverge from ordinal. Windows NLS / PS 5.1 runners
    # often keep the same order as ordinal — then the contrast is N/A (do not fail).
    $cultureOrder = @(
      $pairs | Sort-Object -Property Path | ForEach-Object { $_.Path }
    )
    if ($cultureOrder[0] -eq "runtime/node/node_modules/corepack/package.json") {
      $cultureDigest = Get-RuntimeFingerprintDigestFromPairs -Pairs @(
        $pairs | Sort-Object -Property Path
      )
      ("sha256:$cultureDigest") | Should -Not -Be $info.RuntimeFingerprint
    }
  }

  It "culture Sort-Object Word-sort contrast when host diverges from ordinal" {
    # Explicit skip when this runner's Sort-Object matches ordinal (Windows NLS).
    # Do not delete: documents the ICU vs NLS difference that twice broke releases.
    $dir = Join-Path $TestDrive "fp-ordinal-culture"
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\node\node_modules\corepack") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $dir "runtime\python") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\node\node.exe"), [byte[]](1, 2, 3, 4))
    [System.IO.File]::WriteAllBytes(
      (Join-Path $dir "runtime\node\node_modules\corepack\package.json"),
      [byte[]](5, 6)
    )
    [System.IO.File]::WriteAllBytes((Join-Path $dir "runtime\python\python.exe"), [byte[]](7))
    $pairs = @(Get-RuntimePathSizePairs -Root $dir)
    $cultureOrder = @(
      $pairs | Sort-Object -Property Path | ForEach-Object { $_.Path }
    )
    if ($cultureOrder[0] -ne "runtime/node/node_modules/corepack/package.json") {
      Set-ItResult -Skipped -Because "Host culture Sort-Object matches ordinal for underscore (Windows NLS / PS 5.1); ICU Word-sort contrast N/A. Ordinal order is covered by the previous It."
      return
    }
    $info = Get-RuntimeFingerprint -Root $dir
    $cultureDigest = Get-RuntimeFingerprintDigestFromPairs -Pairs @(
      $pairs | Sort-Object -Property Path
    )
    ("sha256:$cultureDigest") | Should -Not -Be $info.RuntimeFingerprint
  }

  It "N2 Test-IsSafeLogicRelPath rejects ADS reserved trailing" {
    Test-IsSafeLogicRelPath -Path "bridge/foo:ADS" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "CON" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "NUL" | Should -Be $false
    Test-IsSafeLogicRelPath -Path "bridge/foo." | Should -Be $false
    Test-IsSafeLogicRelPath -Path "bridge/foo " | Should -Be $false
  }

  It "N4 Test-IsBackupRootSafe requires install prefix and name pattern" {
    $dir = Join-Path $TestDrive "bak-safe"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $good = Join-Path $dir ".update-backup-20261207-120000"
    New-Item -ItemType Directory -Force -Path $good | Out-Null
    Test-IsBackupRootSafe -InstallDir $dir -BackupRoot $good | Should -Be $true
    $goodGuid = Join-Path $dir ".update-backup-20261207-120000-abcd1234"
    New-Item -ItemType Directory -Force -Path $goodGuid | Out-Null
    Test-IsBackupRootSafe -InstallDir $dir -BackupRoot $goodGuid | Should -Be $true
    Test-IsBackupRootSafe -InstallDir $dir -BackupRoot (Join-Path $TestDrive "outside") | Should -Be $false
    Test-IsBackupRootSafe -InstallDir $dir -BackupRoot (Join-Path $dir "evil") | Should -Be $false
  }

  It "N8 Test-IsHttpsUri rejects http" {
    Test-IsHttpsUri -Uri "https://example.com/a.zip" | Should -Be $true
    Test-IsHttpsUri -Uri "http://example.com/a.zip" | Should -Be $false
    Test-IsHttpsUri -Uri "ftp://example.com/a.zip" | Should -Be $false
  }

  It "LogicZip parameter is declared for offline/QA local zip apply" {
    $text = Get-Content -Raw -Path $script:UpdateScript
    $text | Should -Match '\$LogicZip'
    $text | Should -Match 'Локальный logic-zip'
    $text | Should -Match 'GitHub пропущен'
    $text | Should -Match 'LogicZip допустим только вместе с -Mode logic'
  }

}
