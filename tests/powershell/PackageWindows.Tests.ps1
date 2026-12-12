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
    $text | Should -Match 'PackageKind'
    $text | Should -Match 'SkipLogic'
    $text | Should -Match 'LogicBaseVersion'
    $text | Should -Match 'build_logic_package\.py'
    $text | Should -Match 'RUNTIME_FINGERPRINT'
    $text | Should -Match 'fingerprint-from-zip'
    $text | Should -Match 'sync-from-zip'
    $text | Should -Match 'logicExit -eq 2'
    $text | Should -Match 'Remove-Item -LiteralPath \$LogicZipPath'
    # Host interpreter probe (synthetic CI layouts may ship a dummy python.exe).
    $text | Should -Match 'print\(1\)'
    $text | Should -Match 'hostPyCandidates'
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
    $text | Should -Match 'runtime_fingerprint\.ps1'
  }

  It "copies config glossaries and asr_glossary.toml into OutDir" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'asr_glossary\.toml'
    $text | Should -Match 'glossaries'
    $text | Should -Match 'Join-Path \$configOut "glossaries"'
  }

  It "copies cli-options docs, mock-first-meeting, and config templates" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'cli-options-ru\.md'
    $text | Should -Match 'cli-options-en\.md'
    $text | Should -Match 'mock-first-meeting'
    $text | Should -Match 'jazz-scribe\.toml\.example'
    $text | Should -Match 'selftest\.toml'
    $text | Should -Match 'required-portable-paths\.toml'
  }

  It "packaged layout includes scripts/runtime_fingerprint.ps1 (not just repo sources)" {
    # Regression #14: package-windows copied only update-jazz-scribe.*; fingerprint twin
    # never landed in portable zip → warning + gate Code=4 on -Mode logic.
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'function Copy-PortableUpdaterScripts'
    $text | Should -Match 'Copy-PortableUpdaterScripts\s+-RepoRoot\s+\$Root\s+-LayoutRoot\s+\$OutDir'

    $lines = Get-Content -Path $script:PackageScript
    $start = ($lines | Select-String -Pattern '^function Copy-PortableUpdaterScripts' |
      Select-Object -First 1).LineNumber
    $start | Should -BeGreaterThan 0
    $depth = 0
    $buf = New-Object System.Collections.Generic.List[string]
    for ($i = $start - 1; $i -lt $lines.Count; $i++) {
      $line = $lines[$i]
      $buf.Add($line) | Out-Null
      $depth += ([regex]::Matches($line, '\{')).Count
      $depth -= ([regex]::Matches($line, '\}')).Count
      if ($i -gt ($start - 1) -and $depth -le 0) { break }
    }
    Invoke-Expression ($buf -join "`n")

    $layout = Join-Path $TestDrive "portable-layout"
    New-Item -ItemType Directory -Force -Path $layout | Out-Null
    Copy-PortableUpdaterScripts -RepoRoot $script:RepoRoot -LayoutRoot $layout

    $fp = Join-Path $layout "scripts\runtime_fingerprint.ps1"
    $upd = Join-Path $layout "scripts\update-jazz-scribe.ps1"
    $cmd = Join-Path $layout "scripts\update-jazz-scribe.cmd"
    Test-Path -LiteralPath $fp | Should -Be $true
    Test-Path -LiteralPath $upd | Should -Be $true
    Test-Path -LiteralPath $cmd | Should -Be $true
    $bytes = [System.IO.File]::ReadAllBytes($fp)
    $bytes.Length | Should -BeGreaterThan 3
    $bytes[0] | Should -Be 0xEF
    $bytes[1] | Should -Be 0xBB
    $bytes[2] | Should -Be 0xBF
  }

  It "asserts UTF-8 BOM for non-ASCII packaged .ps1 before zip" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'function Assert-Ps1Utf8BomIfNonAscii'
    $text | Should -Match 'function Assert-PackagedScriptsEncoding'
    $text | Should -Match 'Assert-PackagedScriptsEncoding -LayoutRoot \$OutDir'
    $text | Should -Match '0xEF'
    $text | Should -Match '0xBB'
    $text | Should -Match '0xBF'
    $text | Should -Match 'UTF-8 BOM required for non-ASCII PowerShell script'
  }

  It "Assert-Ps1Utf8BomIfNonAscii rejects non-ASCII .ps1 without BOM" {
    $lines = Get-Content -Path $script:PackageScript
    $start = ($lines | Select-String -Pattern '^function Assert-Ps1Utf8BomIfNonAscii' |
      Select-Object -First 1).LineNumber
    $start | Should -BeGreaterThan 0
    $depth = 0
    $buf = New-Object System.Collections.Generic.List[string]
    for ($i = $start - 1; $i -lt $lines.Count; $i++) {
      $line = $lines[$i]
      $buf.Add($line) | Out-Null
      $depth += ([regex]::Matches($line, '\{')).Count
      $depth -= ([regex]::Matches($line, '\}')).Count
      if ($i -gt ($start - 1) -and $depth -le 0) { break }
    }
    Invoke-Expression ($buf -join "`n")

    $tmp = Join-Path $TestDrive "bom-check"
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $bad = Join-Path $tmp "bad.ps1"
    # UTF-8 Cyrillic "Привет" without BOM — must throw.
    [System.IO.File]::WriteAllBytes($bad, [byte[]](0xD0, 0x9F, 0xD1, 0x80, 0xD0, 0xB8, 0xD0, 0xB2, 0xD0, 0xB5, 0xD1, 0x82))
    { Assert-Ps1Utf8BomIfNonAscii -Path $bad } | Should -Throw

    $good = Join-Path $tmp "good.ps1"
    $withBom = New-Object byte[] 15
    $withBom[0] = 0xEF; $withBom[1] = 0xBB; $withBom[2] = 0xBF
    $payload = [byte[]](0xD0, 0x9F, 0xD1, 0x80, 0xD0, 0xB8, 0xD0, 0xB2, 0xD0, 0xB5, 0xD1, 0x82)
    [Array]::Copy($payload, 0, $withBom, 3, $payload.Length)
    [System.IO.File]::WriteAllBytes($good, $withBom)
    { Assert-Ps1Utf8BomIfNonAscii -Path $good } | Should -Not -Throw

    $ascii = Join-Path $tmp "ascii.ps1"
    Set-Content -LiteralPath $ascii -Value "# ascii only" -Encoding ASCII
    { Assert-Ps1Utf8BomIfNonAscii -Path $ascii } | Should -Not -Throw
  }

  It "bloat trim preserves testing/test and checks ASR imports pre/post trim" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match 'function Test-PortableAsrImports'
    $text | Should -Match 'Label "pre-trim"'
    $text | Should -Match 'Label "post-trim"'
    $text | Should -Match 'NEVER delete directories named "testing" or "test"'
    $text | Should -Match 'Join-Path \$_\.FullName "tests"'
    $text | Should -Not -Match '@\("tests", "test", "testing"\)'
    $text | Should -Not -Match '@\("tests", "test"\)'
    $text | Should -Match '"torch", "torchaudio", "numpy"'
    $text | Should -Match 'numpy>=1\.26,<2'
    $text | Should -Match 'numpy_major='
    $text | Should -Match 'PYTHONUTF8'
    $text | Should -Match 'utf8NoBOM'
  }

  It "sets PYTHONUTF8 for package smoke self-check" {
    $text = Get-Content -Raw -Path $script:PackageScript
    $text | Should -Match '\$env:PYTHONUTF8\s*=\s*"1"'
    $text | Should -Match '\$env:PYTHONIOENCODING\s*=\s*"utf-8"'
  }

  It "Remove-PortableBloat preserves ASR pkgs and testing/; only strips */tests" {
    $tmp = Join-Path $TestDrive "portable-bloat"
    $site = Join-Path $tmp "runtime\python\Lib\site-packages"
    New-Item -ItemType Directory -Force -Path (Join-Path $site "torch\testing") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $site "torch\tests") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $site "numpy\testing") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $site "onnx\test") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $site "onnx\tests") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $site "foo\tests") | Out-Null
    Set-Content -Path (Join-Path $site "torch\testing\__init__.py") -Value "# keep" -Encoding ASCII
    Set-Content -Path (Join-Path $site "torch\tests\x.py") -Value "# keep (preservePkgs)" -Encoding ASCII
    Set-Content -Path (Join-Path $site "numpy\testing\__init__.py") -Value "# keep" -Encoding ASCII
    Set-Content -Path (Join-Path $site "onnx\test\x.py") -Value "# keep (only tests/ trimmed)" -Encoding ASCII
    Set-Content -Path (Join-Path $site "onnx\tests\x.py") -Value "# keep (preservePkgs includes onnx)" -Encoding ASCII
    Set-Content -Path (Join-Path $site "foo\tests\x.py") -Value "# drop" -Encoding ASCII

    # Extract Remove-PortableBloat with brace matching (nested blocks).
    $lines = Get-Content -Path $script:PackageScript
    $start = ($lines | Select-String -Pattern '^function Remove-PortableBloat' |
      Select-Object -First 1).LineNumber
    $start | Should -BeGreaterThan 0
    $depth = 0
    $buf = New-Object System.Collections.Generic.List[string]
    for ($i = $start - 1; $i -lt $lines.Count; $i++) {
      $line = $lines[$i]
      $buf.Add($line) | Out-Null
      $depth += ([regex]::Matches($line, '\{')).Count
      $depth -= ([regex]::Matches($line, '\}')).Count
      if ($i -gt ($start - 1) -and $depth -le 0) { break }
    }
    Invoke-Expression ($buf -join "`n")
    Remove-PortableBloat -RootDir $tmp

    Test-Path (Join-Path $site "torch\testing\__init__.py") | Should -Be $true
    Test-Path (Join-Path $site "torch\tests\x.py") | Should -Be $true
    Test-Path (Join-Path $site "numpy\testing\__init__.py") | Should -Be $true
    Test-Path (Join-Path $site "onnx\test\x.py") | Should -Be $true
    Test-Path (Join-Path $site "onnx\tests\x.py") | Should -Be $true
    Test-Path (Join-Path $site "foo\tests") | Should -Be $false
  }
}
