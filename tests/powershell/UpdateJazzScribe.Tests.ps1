#Requires -Version 5.1
# Pester tests for scripts/update-jazz-scribe.ps1 (version, zip-slip, preserve, DryRun).
$ErrorActionPreference = "Stop"

Describe "update-jazz-scribe.ps1 helpers" {
  BeforeAll {
    $here = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($here)) {
      $here = Split-Path -Parent $PSCommandPath
    }
    $script:RepoRoot = (Resolve-Path (Join-Path $here "../..")).Path
    $script:UpdateScript = Join-Path $script:RepoRoot "scripts/update-jazz-scribe.ps1"
    $env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT = "1"
    . $script:UpdateScript
  }

  AfterAll {
    Remove-Item Env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT -ErrorAction SilentlyContinue
  }

  It "Normalize-VersionString strips v-prefix and rejects garbage" {
    Normalize-VersionString "v0.1.21" | Should -Be "0.1.21"
    Normalize-VersionString "0.1.20" | Should -Be "0.1.20"
    Normalize-VersionString "0.1.21-rc.1" | Should -Be "0.1.21-rc.1"
    Normalize-VersionString "latest" | Should -Be $null
    Normalize-VersionString "" | Should -Be $null
  }

  It "Compare-SemVer orders releases and prereleases" {
    Compare-SemVer -Left "0.1.19" -Right "0.1.20" | Should -Be -1
    Compare-SemVer -Left "0.1.20" -Right "0.1.20" | Should -Be 0
    Compare-SemVer -Left "0.2.0" -Right "0.1.99" | Should -Be 1
    Compare-SemVer -Left "0.1.21-rc.1" -Right "0.1.21" | Should -Be -1
    Compare-SemVer -Left "0.1.21" -Right "0.1.21-rc.1" | Should -Be 1
  }

  It "Get-InstalledVersion reads VERSION file" {
    $dir = Join-Path $TestDrive "install"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    Set-Content -Path (Join-Path $dir "VERSION") -Value "v0.1.21`n" -Encoding utf8
    Get-InstalledVersion -Dir $dir | Should -Be "0.1.21"
  }

  It "Test-LooksLikeSourceCheckout detects repo trees" {
    Test-LooksLikeSourceCheckout -Dir $script:RepoRoot | Should -Be $true
  }

  It "Test-IsPreservedPath keeps models/meetings/logs/browser/.env" {
    Test-IsPreservedPath -RelativePath "models/whisper.bin" | Should -Be $true
    Test-IsPreservedPath -RelativePath "meetings/x/transcript.md" | Should -Be $true
    Test-IsPreservedPath -RelativePath "logs/bridge.log" | Should -Be $true
    Test-IsPreservedPath -RelativePath "runtime\browser\chrome.exe" | Should -Be $true
    Test-IsPreservedPath -RelativePath ".env" | Should -Be $true
    Test-IsPreservedPath -RelativePath "jazz-scribe.cmd" | Should -Be $false
  }

  It "Expand-SafeArchive rejects zip-slip .. entries" {
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zipPath = Join-Path $TestDrive "slip.zip"
    $dest = Join-Path $TestDrive "extract-slip"
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    $zip = [System.IO.Compression.ZipFile]::Open($zipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
      [void]$zip.CreateEntry("../evil.txt")
      [void]$zip.CreateEntry("ok/hello.txt")
    } finally {
      $zip.Dispose()
    }
    { Expand-SafeArchive -ZipPath $zipPath -Destination $dest } |
      Should -Throw
  }

  It "Expand-SafeArchive extracts safe entries only" {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zipPath = Join-Path $TestDrive "safe.zip"
    $dest = Join-Path $TestDrive "extract-safe"
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    $stage = Join-Path $TestDrive "stage-safe"
    New-Item -ItemType Directory -Force -Path (Join-Path $stage "nested") | Out-Null
    Set-Content -Path (Join-Path $stage "nested/file.txt") -Value "ok" -Encoding utf8
    [System.IO.Compression.ZipFile]::CreateFromDirectory($stage, $zipPath)
    Expand-SafeArchive -ZipPath $zipPath -Destination $dest
    Test-Path (Join-Path $dest "nested/file.txt") | Should -Be $true
    (Get-Content (Join-Path $dest "nested/file.txt") -Raw).Trim() | Should -Be "ok"
  }

  It "Expand-SafeArchive staging contains .env.example (dotfile / hidden on Unix pwsh)" {
    # Regression #14: Get-Item without -Force fails on leading-dot names under pwsh/Unix
    # after ExtractToFile, aborting logic unzip with "Could not find item …/.env.example".
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zipPath = Join-Path $TestDrive "env-example.zip"
    $dest = Join-Path $TestDrive "extract-env-example"
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    $zip = [System.IO.Compression.ZipFile]::Open($zipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
      $entry = $zip.CreateEntry(".env.example")
      $sw = New-Object System.IO.StreamWriter($entry.Open())
      try { $sw.Write("JAZZ_SDK_KEY=`n") } finally { $sw.Dispose() }
      $ok = $zip.CreateEntry("logic-manifest.json")
      $sw2 = New-Object System.IO.StreamWriter($ok.Open())
      try { $sw2.Write("{}") } finally { $sw2.Dispose() }
    } finally {
      $zip.Dispose()
    }
    { Expand-SafeArchive -ZipPath $zipPath -Destination $dest } | Should -Not -Throw
    $envPath = Join-Path $dest ".env.example"
    Test-Path -LiteralPath $envPath | Should -Be $true
    $fi = Get-Item -LiteralPath $envPath -Force
    $fi.Length | Should -BeGreaterThan 0
  }

  It "a missing tag is not described as a network outage" {
    $msg = Convert-GitHubReleaseError -Message "GitHub API (404): Not Found" -Tag "v0.1.23"
    $msg | Should -Match "не опубликован"
    $msg | Should -Match "не обрыв сети"
    $formatted = Format-ReleaseLookupError -Message $msg
    $formatted | Should -Match "Релиз не найден"
    $formatted | Should -Not -Match "Сеть/GitHub"
    Format-ReleaseLookupError -Message "GitHub API: The operation has timed out" |
      Should -BeNullOrEmpty
  }

  It "DryRun path is documented and exits before download when imported Main skipped" {
    $text = Get-Content -Raw -Path $script:UpdateScript
    $text | Should -Match '\$DryRun'
    $text | Should -Match '\[DryRun\] Загрузка и установка пропущены'
  }
}
