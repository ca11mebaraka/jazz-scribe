#Requires -Version 5.1
<#
.SYNOPSIS
  Алгоритм runtime fingerprint path-size-v1 (зеркало scripts/runtime_fingerprint.py).

.DESCRIPTION
  Обход runtime/python + runtime/node, исключая product overlay jazz_scribe.
  Без ?? / ?: — совместимо с Windows PowerShell 5.1.
  Dot-source из update-jazz-scribe.ps1 / тестов.
#>

Set-StrictMode -Version Latest

$script:RuntimeFingerprintAlgo = "path-size-v1"

function Normalize-FingerprintRelPath {
  param([AllowNull()][string]$Path)
  if ([string]::IsNullOrWhiteSpace($Path)) { return "" }
  $p = $Path.Replace('\', '/').Trim()
  while ($p.StartsWith('./')) { $p = $p.Substring(2) }
  while ($p.StartsWith('/')) { $p = $p.Substring(1) }
  # Схлопнуть пустые сегменты
  $parts = @($p.Split('/') | Where-Object { $_ -ne '' -and $_ -ne '.' })
  if ($parts.Count -eq 0) { return "" }
  return ($parts -join '/').ToLowerInvariant()
}

function Test-IsProductOverlayPath {
  param([string]$NormalizedPath)
  if ([string]::IsNullOrWhiteSpace($NormalizedPath)) { return $false }
  $n = $NormalizedPath
  if ($n -match '^runtime/python/lib/site-packages/jazz_scribe(/|$)') { return $true }
  if ($n -match '^runtime/python/lib/site-packages/jazz_scribe-[^/]*\.dist-info(/|$)') { return $true }
  if ($n -match '^runtime/python/lib/site-packages/__editable__\.[^/]*jazz_scribe') { return $true }
  return $false
}

function Test-ShouldIncludeFingerprintPath {
  param([string]$NormalizedPath)
  if ([string]::IsNullOrWhiteSpace($NormalizedPath)) { return $false }
  $n = $NormalizedPath
  $underPython = ($n -eq 'runtime/python') -or $n.StartsWith('runtime/python/')
  $underNode = ($n -eq 'runtime/node') -or $n.StartsWith('runtime/node/')
  if (-not ($underPython -or $underNode)) { return $false }
  if ($n -eq 'runtime/browser' -or $n.StartsWith('runtime/browser/')) { return $false }
  if (Test-IsProductOverlayPath -NormalizedPath $n) { return $false }
  return $true
}

function Normalize-RuntimeFingerprintValue {
  param([AllowNull()][string]$Value)
  if ([string]::IsNullOrWhiteSpace($Value)) {
    throw "пустой runtime_fingerprint"
  }
  $raw = $Value.Trim()
  $hexpart = $raw
  if ($raw -match '^(?i)sha256:(.+)$') {
    $hexpart = $Matches[1].Trim()
  }
  $hexpart = $hexpart.ToLowerInvariant()
  if ($hexpart -notmatch '^[0-9a-f]{64}$') {
    throw "некорректный fingerprint: $Value"
  }
  return "sha256:$hexpart"
}

function Test-RuntimeFingerprintsEqual {
  param([string]$Left, [string]$Right)
  try {
    $a = Normalize-RuntimeFingerprintValue -Value $Left
    $b = Normalize-RuntimeFingerprintValue -Value $Right
    return ($a -eq $b)
  } catch {
    return $false
  }
}

function Get-RuntimePathSizePairs {
  param([Parameter(Mandatory = $true)][string]$Root)
  $rootFull = [System.IO.Path]::GetFullPath($Root)
  if (-not (Test-Path -LiteralPath $rootFull -PathType Container)) {
    throw "корень установки не каталог: $rootFull"
  }

  $pairs = New-Object System.Collections.Generic.List[object]
  $roots = @(
    (Join-Path $rootFull "runtime\python"),
    (Join-Path $rootFull "runtime/python"),
    (Join-Path $rootFull "runtime\node"),
    (Join-Path $rootFull "runtime/node")
  )
  $seenDirs = @{}
  foreach ($dir in $roots) {
    if (-not (Test-Path -LiteralPath $dir -PathType Container)) { continue }
    $dirFull = [System.IO.Path]::GetFullPath($dir)
    if ($seenDirs.ContainsKey($dirFull.ToLowerInvariant())) { continue }
    $seenDirs[$dirFull.ToLowerInvariant()] = $true

    Get-ChildItem -LiteralPath $dirFull -Recurse -Force -File -ErrorAction Stop | ForEach-Object {
      $item = $_
      # ReparsePoint / symlink
      if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        $relBad = $item.FullName.Substring($rootFull.Length).TrimStart('\', '/')
        throw "symlink/reparse не допускается в runtime fingerprint: $relBad"
      }
      $rel = $item.FullName.Substring($rootFull.Length).TrimStart('\', '/')
      $norm = Normalize-FingerprintRelPath -Path $rel
      if (-not (Test-ShouldIncludeFingerprintPath -NormalizedPath $norm)) { return }
      $pairs.Add([pscustomobject]@{ Path = $norm; Size = [int64]$item.Length }) | Out-Null
    }
  }

  $sorted = @($pairs | Sort-Object -Property Path)
  return $sorted
}

function Get-RuntimeFingerprintDigestFromPairs {
  param([object[]]$Pairs)
  $sb = New-Object System.Text.StringBuilder
  foreach ($pair in @($Pairs)) {
    [void]$sb.Append($pair.Path)
    [void]$sb.Append("`n")
    [void]$sb.Append([string]$pair.Size)
    [void]$sb.Append("`n")
  }
  $bytes = [System.Text.Encoding]::UTF8.GetBytes($sb.ToString())
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try {
    $hash = $sha.ComputeHash($bytes)
  } finally {
    $sha.Dispose()
  }
  $hex = ([System.BitConverter]::ToString($hash) -replace '-', '').ToLowerInvariant()
  return $hex
}

function Get-RuntimeFingerprint {
  param([Parameter(Mandatory = $true)][string]$Root)
  $pairs = @(Get-RuntimePathSizePairs -Root $Root)
  $digest = Get-RuntimeFingerprintDigestFromPairs -Pairs $pairs
  return @{
    Algo                 = $script:RuntimeFingerprintAlgo
    RuntimeFingerprint   = "sha256:$digest"
    FileCount            = $pairs.Count
    Pairs                = $pairs
  }
}

function Read-RuntimeFingerprintFile {
  param([Parameter(Mandatory = $true)][string]$Root)
  $path = Join-Path $Root "RUNTIME_FINGERPRINT"
  if (-not (Test-Path -LiteralPath $path)) { return $null }
  $lines = @(Get-Content -LiteralPath $path -ErrorAction Stop | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
  if ($lines.Count -lt 2) {
    throw "RUNTIME_FINGERPRINT: нужно минимум 2 непустые строки"
  }
  $algo = $lines[0]
  $fp = Normalize-RuntimeFingerprintValue -Value $lines[1]
  return @{ Algo = $algo; RuntimeFingerprint = $fp }
}

function Write-RuntimeFingerprintFile {
  param(
    [Parameter(Mandatory = $true)][string]$Root,
    [string]$Fingerprint = ""
  )
  if ([string]::IsNullOrWhiteSpace($Fingerprint)) {
    $info = Get-RuntimeFingerprint -Root $Root
    $Fingerprint = [string]$info.RuntimeFingerprint
  } else {
    $Fingerprint = Normalize-RuntimeFingerprintValue -Value $Fingerprint
  }
  $path = Join-Path $Root "RUNTIME_FINGERPRINT"
  $content = "{0}`n{1}`n" -f $script:RuntimeFingerprintAlgo, $Fingerprint
  # ASCII без BOM (PS 5.1 Set-Content -Encoding UTF8 пишет BOM).
  $enc = New-Object System.Text.UTF8Encoding $false
  [System.IO.File]::WriteAllText($path, $content, $enc)
  return $path
}

function Get-InstallRuntimeFingerprint {
  <#
  .SYNOPSIS
    Читает RUNTIME_FINGERPRINT если валиден; иначе пересчитывает обходом.
  #>
  param([Parameter(Mandatory = $true)][string]$Root)
  try {
    $fromFile = Read-RuntimeFingerprintFile -Root $Root
    if ($null -ne $fromFile -and $fromFile.Algo -eq $script:RuntimeFingerprintAlgo) {
      return [string]$fromFile.RuntimeFingerprint
    }
  } catch {
    # fallback на обход
  }
  $py = Join-Path $Root "runtime\python"
  $node = Join-Path $Root "runtime\node"
  if (-not (Test-Path -LiteralPath $py) -and -not (Test-Path -LiteralPath (Join-Path $Root "runtime/python"))) {
    return $null
  }
  $info = Get-RuntimeFingerprint -Root $Root
  return [string]$info.RuntimeFingerprint
}
