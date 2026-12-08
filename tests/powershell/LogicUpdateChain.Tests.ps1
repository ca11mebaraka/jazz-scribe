#Requires -Version 5.1
# Pester: logic-update chain (-AllowChain). Синтетические манифесты / малые zip.
# Проверено на pwsh 7+; Windows PowerShell 5.1 — см. CI/отчёт (отдельной джобы powershell51 нет).
$ErrorActionPreference = "Stop"

Describe "logic update chain" {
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

    function script:New-TinyInstall {
      param([string]$Root, [string]$Version, [byte[]]$PyBytes = $null)
      if ($null -eq $PyBytes) { $PyBytes = [byte[]](80, 89, 1, 2) }
      New-Item -ItemType Directory -Force -Path (Join-Path $Root "runtime\python") | Out-Null
      New-Item -ItemType Directory -Force -Path (Join-Path $Root "runtime\node") | Out-Null
      [System.IO.File]::WriteAllBytes((Join-Path $Root "runtime\python\python.exe"), $PyBytes)
      [System.IO.File]::WriteAllBytes((Join-Path $Root "runtime\node\node.exe"), [byte[]](78, 79))
      Set-Content -Path (Join-Path $Root "VERSION") -Value $Version -Encoding ASCII
      Set-Content -Path (Join-Path $Root "app.txt") -Value ("app-$Version") -Encoding ASCII
      return (Get-RuntimeFingerprint -Root $Root).RuntimeFingerprint
    }

    function script:New-LogicStaging {
      param(
        [string]$StageRoot,
        [string]$Version,
        [string]$BaseVersion,
        [string]$Fingerprint,
        [string]$AppContent,
        [string[]]$Deleted = @()
      )
      if (Test-Path -LiteralPath $StageRoot) {
        Remove-Item -LiteralPath $StageRoot -Recurse -Force
      }
      New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null
      Set-Content -Path (Join-Path $StageRoot "VERSION") -Value $Version -Encoding ASCII -NoNewline
      Set-Content -Path (Join-Path $StageRoot "app.txt") -Value $AppContent -Encoding ASCII
      $shaVer = (Get-FileHash -LiteralPath (Join-Path $StageRoot "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
      $shaApp = (Get-FileHash -LiteralPath (Join-Path $StageRoot "app.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
      $sizeVer = [int64](Get-Item (Join-Path $StageRoot "VERSION")).Length
      $sizeApp = [int64](Get-Item (Join-Path $StageRoot "app.txt")).Length
      $manifest = [pscustomobject]@{
        schema_version           = 1
        version                  = $Version
        base_version             = $BaseVersion
        runtime_fingerprint      = $Fingerprint
        runtime_fingerprint_algo = "path-size-v1"
        files                    = @(
          [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = $sizeVer },
          [pscustomobject]@{ path = "app.txt"; sha256 = $shaApp; size = $sizeApp }
        )
        deleted                  = @($Deleted)
        post_install             = @()
      }
      $json = ($manifest | ConvertTo-Json -Depth 6)
      $enc = New-Object System.Text.UTF8Encoding $false
      [System.IO.File]::WriteAllText((Join-Path $StageRoot "logic-manifest.json"), $json, $enc)
      return $manifest
    }

    function script:New-LogicZipFromStaging {
      param([string]$StageRoot, [string]$ZipPath)
      if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
      Add-Type -AssemblyName System.IO.Compression.FileSystem
      [System.IO.Compression.ZipFile]::CreateFromDirectory($StageRoot, $ZipPath)
      return $ZipPath
    }
  }

  AfterAll {
    Remove-Item Env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT -ErrorAction SilentlyContinue
  }

  It "1) plan 0.1.27->0.1.29 via 0.1.28 applies both steps" {
    $dir = Join-Path $TestDrive "chain-ok-install"
    $fp = New-TinyInstall -Root $dir -Version "0.1.27"
    $stage28 = Join-Path $TestDrive "stage-0.1.28"
    $stage29 = Join-Path $TestDrive "stage-0.1.29"
    $null = New-LogicStaging -StageRoot $stage28 -Version "0.1.28" -BaseVersion "0.1.27" `
      -Fingerprint $fp -AppContent "app-0.1.28"
    $null = New-LogicStaging -StageRoot $stage29 -Version "0.1.29" -BaseVersion "0.1.28" `
      -Fingerprint $fp -AppContent "app-0.1.29"
    $zip28 = New-LogicZipFromStaging -StageRoot $stage28 -ZipPath (Join-Path $TestDrive "jazz-scribe-0.1.28-win-x64-logic.zip")
    $zip29 = New-LogicZipFromStaging -StageRoot $stage29 -ZipPath (Join-Path $TestDrive "jazz-scribe-0.1.29-win-x64-logic.zip")

    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.28" -BaseVersion "0.1.27" -Size ([long](Get-Item $zip28).Length) -ZipPath $zip28),
      (New-LogicChainCatalogEntry -Version "0.1.29" -BaseVersion "0.1.28" -Size ([long](Get-Item $zip29).Length) -ZipPath $zip29)
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.29" `
      -Catalog $cat -MaxSteps $script:MaxLogicChainSteps
    $plan.Ok | Should -Be $true
    $plan.Steps.Count | Should -Be 2

    $work = Join-Path $TestDrive "work-chain-ok"
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    $result = Invoke-LogicChainFromSteps -InstallDir $dir -InstalledVersion "0.1.27" -Plan $plan -WorkDir $work
    $result.TargetVersion | Should -Be "0.1.29"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.29"
    (Get-Content (Join-Path $dir "app.txt") -Raw).Trim() | Should -Be "app-0.1.29"
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
  }

  It "2) missing intermediates refuse with full suggestion and no download" {
    $script:LogicZipDownloadCount = 0
    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.31" -BaseVersion "0.1.30" -Size 1000 -ZipPath "C:\no-download\x.zip")
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.31" `
      -Catalog $cat -MaxSteps $script:MaxLogicChainSteps
    $plan.Ok | Should -Be $false
    $plan.SuggestFull | Should -Be $true
    $plan.Reason | Should -Match "Full"
    $plan.Reason | Should -Match "0\.1\.31"
    $script:LogicZipDownloadCount | Should -Be 0
  }

  It "3) second step failure rolls back to 0.1.27 not mid 0.1.28" {
    $dir = Join-Path $TestDrive "chain-fail-install"
    $fp = New-TinyInstall -Root $dir -Version "0.1.27"
    Set-Content -Path (Join-Path $dir "keep-orig.txt") -Value "origin" -Encoding ASCII

    $stage28 = Join-Path $TestDrive "stage-fail-28"
    $null = New-LogicStaging -StageRoot $stage28 -Version "0.1.28" -BaseVersion "0.1.27" `
      -Fingerprint $fp -AppContent "app-0.1.28"
    $zip28 = New-LogicZipFromStaging -StageRoot $stage28 -ZipPath (Join-Path $TestDrive "fail-0.1.28-logic.zip")

    # Шаг 2: staging с файлом bridge как файл в install — Copy-Item в каталог упадёт после частичных записей.
    $stage29 = Join-Path $TestDrive "stage-fail-29"
    New-Item -ItemType Directory -Force -Path (Join-Path $stage29 "bridge") | Out-Null
    Set-Content -Path (Join-Path $stage29 "VERSION") -Value "0.1.29" -Encoding ASCII -NoNewline
    Set-Content -Path (Join-Path $stage29 "app.txt") -Value "app-0.1.29-partial" -Encoding ASCII
    Set-Content -Path (Join-Path $stage29 "bridge\app.js") -Value "newjs" -Encoding ASCII
    # В install «bridge» — файл, не каталог: apply bridge/app.js упадёт.
    Set-Content -Path (Join-Path $dir "bridge") -Value "not-a-dir" -Encoding ASCII

    $shaVer = (Get-FileHash -LiteralPath (Join-Path $stage29 "VERSION") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaApp = (Get-FileHash -LiteralPath (Join-Path $stage29 "app.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaJs = (Get-FileHash -LiteralPath (Join-Path $stage29 "bridge\app.js") -Algorithm SHA256).Hash.ToLowerInvariant()
    $man29 = [pscustomobject]@{
      schema_version           = 1
      version                  = "0.1.29"
      base_version             = "0.1.28"
      runtime_fingerprint      = $fp
      runtime_fingerprint_algo = "path-size-v1"
      files                    = @(
        [pscustomobject]@{ path = "VERSION"; sha256 = $shaVer; size = [int64](Get-Item (Join-Path $stage29 "VERSION")).Length },
        [pscustomobject]@{ path = "app.txt"; sha256 = $shaApp; size = [int64](Get-Item (Join-Path $stage29 "app.txt")).Length },
        [pscustomobject]@{ path = "bridge/app.js"; sha256 = $shaJs; size = [int64](Get-Item (Join-Path $stage29 "bridge\app.js")).Length }
      )
      deleted                  = @()
      post_install             = @()
    }
    $json = ($man29 | ConvertTo-Json -Depth 6)
    $enc = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText((Join-Path $stage29 "logic-manifest.json"), $json, $enc)
    $zip29 = New-LogicZipFromStaging -StageRoot $stage29 -ZipPath (Join-Path $TestDrive "fail-0.1.29-logic.zip")

    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.28" -BaseVersion "0.1.27" -Size ([long](Get-Item $zip28).Length) -ZipPath $zip28),
      (New-LogicChainCatalogEntry -Version "0.1.29" -BaseVersion "0.1.28" -Size ([long](Get-Item $zip29).Length) -ZipPath $zip29)
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.29" -Catalog $cat
    $plan.Ok | Should -Be $true

    $work = Join-Path $TestDrive "work-chain-fail"
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    { Invoke-LogicChainFromSteps -InstallDir $dir -InstalledVersion "0.1.27" -Plan $plan -WorkDir $work } |
      Should -Throw

    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.27"
    (Get-Content (Join-Path $dir "app.txt") -Raw).Trim() | Should -Be "app-0.1.27"
    (Get-Content (Join-Path $dir "keep-orig.txt") -Raw).Trim() | Should -Be "origin"
    Test-Path (Join-Path $dir "bridge\app.js") | Should -Be $false
  }

  It "4) fingerprint drift on any step refuses before writes" {
    $dir = Join-Path $TestDrive "chain-fp-install"
    $fp = New-TinyInstall -Root $dir -Version "0.1.27"
    $stage28 = Join-Path $TestDrive "stage-fp-28"
    $null = New-LogicStaging -StageRoot $stage28 -Version "0.1.28" -BaseVersion "0.1.27" `
      -Fingerprint ("sha256:" + ("11" * 32)) -AppContent "app-0.1.28"
    $zip28 = New-LogicZipFromStaging -StageRoot $stage28 -ZipPath (Join-Path $TestDrive "fp-0.1.28-logic.zip")
    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.28" -BaseVersion "0.1.27" -Size ([long](Get-Item $zip28).Length) -ZipPath $zip28)
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.28" -Catalog $cat
    $plan.Ok | Should -Be $true
    $work = Join-Path $TestDrive "work-fp"
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    { Invoke-LogicChainFromSteps -InstallDir $dir -InstalledVersion "0.1.27" -Plan $plan -WorkDir $work } |
      Should -Throw -ExpectedMessage "*fingerprint*"
    (Get-Content (Join-Path $dir "VERSION") -Raw).Trim() | Should -Be "0.1.27"
    (Get-Content (Join-Path $dir "app.txt") -Raw).Trim() | Should -Be "app-0.1.27"
    Test-Path (Join-Path $dir ".update-in-progress.json") | Should -Be $false
    $fp | Should -Match '^sha256:'
  }

  It "5) chain longer than MaxLogicChainSteps suggests full without download" {
    $script:LogicZipDownloadCount = 0
    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.28" -BaseVersion "0.1.27" -Size 10),
      (New-LogicChainCatalogEntry -Version "0.1.29" -BaseVersion "0.1.28" -Size 10),
      (New-LogicChainCatalogEntry -Version "0.1.30" -BaseVersion "0.1.29" -Size 10),
      (New-LogicChainCatalogEntry -Version "0.1.31" -BaseVersion "0.1.30" -Size 10)
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.31" `
      -Catalog $cat -MaxSteps 3
    $plan.Ok | Should -Be $false
    $plan.SuggestFull | Should -Be $true
    # ASCII-only: PS 5.1 may mis-decode Cyrillic in .ps1 without BOM (CI Windows).
    $plan.Reason | Should -Match "limit=3"
    $plan.Reason | Should -Match "Full"
    $script:LogicZipDownloadCount | Should -Be 0
  }

  It "online hole without logic on intermediate refuses before download" {
    $script:LogicZipDownloadCount = 0
    $cat = @(
      (New-LogicChainCatalogEntry -Version "0.1.31" -Size 999)
    )
    $plan = Build-LogicChainPlanFromCatalog -InstalledVersion "0.1.27" -TargetVersion "0.1.31" `
      -Catalog $cat -MaxSteps 3 -AllReleaseVersions @("0.1.27", "0.1.28", "0.1.29", "0.1.30", "0.1.31")
    $plan.Ok | Should -Be $false
    $plan.Reason | Should -Match "0\.1\.28"
    $plan.SuggestFull | Should -Be $true
    $script:LogicZipDownloadCount | Should -Be 0
  }

  It "AllowChain and MaxLogicChainSteps are declared" {
    $text = Get-Content -Raw -Path $script:UpdateScript
    $text | Should -Match '\$AllowChain'
    $text | Should -Match 'MaxLogicChainSteps\s*=\s*3'
    $text | Should -Match 'logic-chain'
    $text | Should -Match 'Build-LogicChainPlanFromCatalog'
  }
}
