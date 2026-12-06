#Requires -Version 5.1
<#
.SYNOPSIS
  Скачивает и устанавливает актуальный portable-релиз jazz-scribe (win-x64).

.DESCRIPTION
  Без прав администратора, без внешних зависимостей (встроенный PowerShell 5.1+).
  Сохраняет пользовательские данные: models/, meetings/, logs/, runtime/browser, .env и конфиги.
  Токен для приватного репозитория — только из GITHUB_TOKEN / GH_TOKEN (не из аргументов).

.PARAMETER InstallDir
  Каталог установки. По умолчанию: текущий каталог с jazz-scribe.cmd, иначе .\jazz-scribe.

.PARAMETER Version
  Конкретная версия (0.1.20 или v0.1.20). По умолчанию — последний релиз.

.PARAMETER Force
  Переустановить даже если версия совпадает.

.PARAMETER DryRun
  Только показать план, ничего не скачивать и не менять.

.PARAMETER KeepZip
  Не удалять скачанный zip после установки.

.PARAMETER Prerelease
  Разрешить pre-release при выборе «последнего» релиза.

.EXAMPLE
  .\scripts\update-jazz-scribe.cmd

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\update-jazz-scribe.ps1 -InstallDir "$env:USERPROFILE\Apps\jazz-scribe" -DryRun

.NOTES
  Коды выхода:
    0  — успех (обновлено или уже актуальная версия)
    1  — ошибка аргументов / общая
    2  — сеть / GitHub API
    3  — несовпадение размера или SHA256
    4  — ошибка распаковки / установки / отката
#>
[CmdletBinding()]
param(
  [string]$InstallDir = "",
  [string]$Version = "",
  [switch]$Force,
  [switch]$DryRun,
  [switch]$KeepZip,
  [switch]$Prerelease
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:RepoOwner = "ca11mebaraka"
$script:RepoName = "jazz-scribe"
$script:AssetRegex = '^jazz-scribe-(?<ver>[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)-win-x64\.zip$'
$script:DownloadTimeoutSec = 7200
$script:MaxDownloadAttempts = 5
$script:ApiTimeoutSec = 120

# --- Exit helpers -----------------------------------------------------------

function Exit-WithCode {
  param([int]$Code, [string]$Message = "")
  if ($Message) {
    if ($Code -eq 0) {
      Write-Host $Message
    } else {
      # Avoid Write-Error: under $ErrorActionPreference=Stop it becomes a terminating throw.
      Write-Host "ОШИБКА: $Message" -ForegroundColor Red
    }
  }
  exit $Code
}

function Convert-GitHubReleaseError {
  param([string]$Message, [string]$Tag)
  # A missing tag (0.1.23 before it is published) is not a dropped connection.
  if ($Message -match 'GitHub API \(404\)') {
    return "Релиз $Tag не опубликован (нет такого тега). Это не обрыв сети."
  }
  return $Message
}

function Format-ReleaseLookupError {
  param([string]$Message)
  if ($Message -match 'Релиз |Не найден релиз|Некорректная версия|В релизе ') {
    return (
      "Релиз не найден: $Message " +
      "Это не обрыв сети. Повторите без -Version, чтобы взять последний опубликованный релиз, " +
      "или дождитесь тега. Не скачивайте zip вручную с чужим именем."
    )
  }
  return $null
}

function Write-Info([string]$Message) { Write-Host "[info] $Message" }
function Write-WarnRu([string]$Message) { Write-Warning $Message }
function Write-Step([string]$Message) { Write-Host ""; Write-Host "==> $Message" }

# --- Version helpers (also covered by tests/test_update_jazz_scribe.py) ------

function Normalize-VersionString {
  param([AllowNull()][string]$Value)
  if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
  $v = $Value.Trim()
  if ($v -match '^v(?<n>.+)$') { $v = $Matches['n'] }
  if ($v -match '^(?<n>\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)$') { return $Matches['n'] }
  return $null
}

function Compare-SemVer {
  param([string]$Left, [string]$Right)
  $a = Normalize-VersionString $Left
  $b = Normalize-VersionString $Right
  if ($null -eq $a -and $null -eq $b) { return 0 }
  if ($null -eq $a) { return -1 }
  if ($null -eq $b) { return 1 }
  $ap = $a.Split('-', 2)
  $bp = $b.Split('-', 2)
  $an = $ap[0].Split('.') | ForEach-Object { [int]$_ }
  $bn = $bp[0].Split('.') | ForEach-Object { [int]$_ }
  while ($an.Count -lt 3) { $an += 0 }
  while ($bn.Count -lt 3) { $bn += 0 }
  for ($i = 0; $i -lt 3; $i++) {
    if ($an[$i] -lt $bn[$i]) { return -1 }
    if ($an[$i] -gt $bn[$i]) { return 1 }
  }
  $apre = if ($ap.Count -gt 1) { $ap[1] } else { "" }
  $bpre = if ($bp.Count -gt 1) { $bp[1] } else { "" }
  if ($apre -eq "" -and $bpre -eq "") { return 0 }
  if ($apre -eq "") { return 1 }   # release > prerelease
  if ($bpre -eq "") { return -1 }
  return [string]::CompareOrdinal($apre, $bpre)
}

# --- Install dir / installed version ----------------------------------------

function Resolve-InstallDirectory {
  param([string]$Requested)
  if (-not [string]::IsNullOrWhiteSpace($Requested)) {
    if (-not [System.IO.Path]::IsPathRooted($Requested)) {
      $Requested = Join-Path (Get-Location).Path $Requested
    }
    return [System.IO.Path]::GetFullPath($Requested)
  }

  $cwd = (Get-Location).Path
  if ((Test-Path (Join-Path $cwd "jazz-scribe.cmd")) -and -not (Test-LooksLikeSourceCheckout -Dir $cwd)) {
    return $cwd
  }

  $scriptRoot = $PSScriptRoot
  if ($scriptRoot) {
    $parent = Split-Path -Parent $scriptRoot
    if ((Test-Path (Join-Path $parent "jazz-scribe.cmd")) -and
        -not (Test-LooksLikeSourceCheckout -Dir $parent)) {
      return $parent
    }
    # scripts/ inside a portable tree: InstallDir = parent of scripts
    if ((Split-Path -Leaf $scriptRoot) -eq "scripts" -and
        (Test-Path (Join-Path $parent "runtime")) -and
        -not (Test-LooksLikeSourceCheckout -Dir $parent)) {
      return $parent
    }
  }

  return [System.IO.Path]::GetFullPath((Join-Path $cwd "jazz-scribe"))
}

function Get-InstalledVersion {
  param([string]$Dir)
  if (-not (Test-Path $Dir)) { return $null }

  $versionFile = Join-Path $Dir "VERSION"
  if (Test-Path $versionFile) {
    $raw = (Get-Content -Path $versionFile -TotalCount 1 -ErrorAction SilentlyContinue)
    $n = Normalize-VersionString $raw
    if ($n) { return $n }
  }

  $py = Join-Path $Dir "runtime\python\python.exe"
  if (-not (Test-Path $py)) { $py = Join-Path $Dir "runtime/python/python.exe" }
  if (Test-Path $py) {
    try {
      $out = & $py -c "from jazz_scribe import __version__; print(__version__)" 2>$null
      if ($LASTEXITCODE -eq 0 -and $out) {
        $n = Normalize-VersionString ([string]$out).Trim()
        if ($n) { return $n }
      }
    } catch { }
  }

  return $null
}

function Test-LooksLikeInstall {
  param([string]$Dir)
  if (-not (Test-Path $Dir)) { return $false }
  return (Test-Path (Join-Path $Dir "jazz-scribe.cmd"))
}

function Test-LooksLikeSourceCheckout {
  param([string]$Dir)
  # Guard: never overwrite a git/source tree mistaken for a portable install.
  if (Test-Path (Join-Path $Dir "src\jazz_scribe")) { return $true }
  if (Test-Path (Join-Path $Dir "src/jazz_scribe")) { return $true }
  $hasPyProject = Test-Path (Join-Path $Dir "pyproject.toml")
  $hasPackageScript = (Test-Path (Join-Path $Dir "scripts\package-windows.ps1")) -or
    (Test-Path (Join-Path $Dir "scripts/package-windows.ps1"))
  if ($hasPyProject -and $hasPackageScript) { return $true }
  return $false
}

# --- GitHub API -------------------------------------------------------------

function Get-GitHubToken {
  foreach ($name in @("GITHUB_TOKEN", "GH_TOKEN")) {
    $v = [Environment]::GetEnvironmentVariable($name)
    if (-not [string]::IsNullOrWhiteSpace($v)) { return $v.Trim() }
  }
  return $null
}

function Get-ApiHeaders {
  $headers = @{
    "Accept"     = "application/vnd.github+json"
    "User-Agent" = "jazz-scribe-updater"
  }
  $token = Get-GitHubToken
  if ($token) {
    $headers["Authorization"] = "Bearer $token"
  }
  return $headers
}

function Invoke-GitHubJson {
  param([string]$Uri)
  $headers = Get-ApiHeaders
  try {
    # PS 5.1: Invoke-RestMethod; long timeout for slow links
    return Invoke-RestMethod -Uri $Uri -Headers $headers -Method Get -TimeoutSec $script:ApiTimeoutSec
  } catch {
    $msg = $_.Exception.Message
    $code = $null
    if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
      $code = [int]$_.Exception.Response.StatusCode
    }
    if ($code -eq 401 -or $code -eq 403 -or $code -eq 404) {
      throw "GitHub API ($code): $msg. Для приватного репозитория задайте GITHUB_TOKEN или GH_TOKEN в окружении."
    }
    throw "GitHub API: $msg"
  }
}

function Find-WinZipAsset {
  param($Assets)
  if ($null -eq $Assets) { return $null }
  foreach ($a in @($Assets)) {
    if ($a.name -match $script:AssetRegex) { return $a }
  }
  return $null
}

function Get-TargetRelease {
  param(
    [string]$WantedVersion,
    [switch]$AllowPrerelease
  )
  $base = "https://api.github.com/repos/$($script:RepoOwner)/$($script:RepoName)"

  if (-not [string]::IsNullOrWhiteSpace($WantedVersion)) {
    $norm = Normalize-VersionString $WantedVersion
    if (-not $norm) { throw "Некорректная версия: $WantedVersion" }
    $tag = "v$norm"
    try {
      $rel = Invoke-GitHubJson -Uri "$base/releases/tags/$tag"
    } catch {
      throw (Convert-GitHubReleaseError -Message $_.Exception.Message -Tag $tag)
    }
    $asset = Find-WinZipAsset -Assets $rel.assets
    if (-not $asset) {
      throw "В релизе $tag нет актива jazz-scribe-*-win-x64.zip"
    }
    return @{
      Tag          = $rel.tag_name
      Version      = $norm
      Prerelease   = [bool]$rel.prerelease
      AssetName    = [string]$asset.name
      DownloadUrl  = [string]$asset.browser_download_url
      Size         = [long]$asset.size
      Digest       = $(if ($asset.PSObject.Properties.Name -contains "digest") { [string]$asset.digest } else { "" })
      ApiAssetUrl  = [string]$asset.url
      ReleaseBody  = [string]$rel.body
      Assets       = @($rel.assets)
    }
  }

  if (-not $AllowPrerelease) {
    try {
      $rel = Invoke-GitHubJson -Uri "$base/releases/latest"
      $asset = Find-WinZipAsset -Assets $rel.assets
      if ($asset) {
        $norm = Normalize-VersionString $rel.tag_name
        if (-not $norm -and ($asset.name -match $script:AssetRegex)) {
          $norm = $Matches['ver']
        }
        if ($norm) {
          return @{
            Tag          = $rel.tag_name
            Version      = $norm
            Prerelease   = [bool]$rel.prerelease
            AssetName    = [string]$asset.name
            DownloadUrl  = [string]$asset.browser_download_url
            Size         = [long]$asset.size
            Digest       = $(if ($asset.PSObject.Properties.Name -contains "digest") { [string]$asset.digest } else { "" })
            ApiAssetUrl  = [string]$asset.url
            ReleaseBody  = [string]$rel.body
            Assets       = @($rel.assets)
          }
        }
      }
    } catch {
      Write-WarnRu "releases/latest недоступен ($($_.Exception.Message)); перечисляю релизы…"
    }
  }

  $page = 1
  while ($page -le 5) {
    $list = Invoke-GitHubJson -Uri "$base/releases?per_page=30&page=$page"
    if (-not $list -or @($list).Count -eq 0) { break }
    foreach ($rel in @($list)) {
      if ($rel.draft) { continue }
      if ($rel.prerelease -and -not $AllowPrerelease) { continue }
      $asset = Find-WinZipAsset -Assets $rel.assets
      if (-not $asset) { continue }
      $norm = Normalize-VersionString $rel.tag_name
      if (-not $norm -and ($asset.name -match $script:AssetRegex)) { $norm = $Matches['ver'] }
      if (-not $norm) { continue }
      return @{
        Tag          = $rel.tag_name
        Version      = $norm
        Prerelease   = [bool]$rel.prerelease
        AssetName    = [string]$asset.name
        DownloadUrl  = [string]$asset.browser_download_url
        Size         = [long]$asset.size
        Digest       = $(if ($asset.PSObject.Properties.Name -contains "digest") { [string]$asset.digest } else { "" })
        ApiAssetUrl  = [string]$asset.url
        ReleaseBody  = [string]$rel.body
        Assets       = @($rel.assets)
      }
    }
    $page++
  }
  throw "Не найден релиз с активом jazz-scribe-*-win-x64.zip"
}

function Resolve-ExpectedSha256 {
  param($ReleaseInfo)
  # 1) GitHub asset digest (API field "digest": "sha256:…")
  if ($ReleaseInfo.Digest -and $ReleaseInfo.Digest -match '^sha256:([0-9a-fA-F]{64})$') {
    return $Matches[1].ToLowerInvariant()
  }
  # 2) Companion checksum assets
  $candidates = @(
    "$($ReleaseInfo.AssetName).sha256",
    "$($ReleaseInfo.AssetName).sha256.txt",
    "SHA256SUMS",
    "SHA256SUMS.txt",
    "checksums.txt",
    "checksums.sha256"
  )
  foreach ($name in $candidates) {
    $asset = @($ReleaseInfo.Assets) | Where-Object { $_.name -eq $name } | Select-Object -First 1
    if (-not $asset) { continue }
    try {
      $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-sum-" + [guid]::NewGuid().ToString("n") + ".txt")
      Invoke-DownloadFile -Uri $asset.browser_download_url -OutFile $tmp -ExpectedSize ([long]$asset.size) -ApiAssetUrl ([string]$asset.url) | Out-Null
      $text = Get-Content -Path $tmp -Raw -ErrorAction Stop
      Remove-Item -Force $tmp -ErrorAction SilentlyContinue
      # formats: "hash  filename" | "hash *filename" | "filename: hash" | bare hash
      if ($text -match '(?im)([0-9a-f]{64})\s+\*?' + [regex]::Escape($ReleaseInfo.AssetName)) {
        return $Matches[1].ToLowerInvariant()
      }
      if ($text -match '(?im)' + [regex]::Escape($ReleaseInfo.AssetName) + '\s*[:=]\s*([0-9a-f]{64})') {
        return $Matches[1].ToLowerInvariant()
      }
      if ($text.Trim() -match '^(?i)([0-9a-f]{64})$') {
        return $Matches[1].ToLowerInvariant()
      }
    } catch {
      Write-WarnRu "Не удалось прочитать checksum-актив $($asset.name): $($_.Exception.Message)"
    }
  }
  return $null
}

# --- Download with resume / retries ----------------------------------------

function Invoke-DownloadFile {
  param(
    [string]$Uri,
    [string]$OutFile,
    [long]$ExpectedSize = 0,
    [string]$ApiAssetUrl = ""
  )

  $dir = Split-Path -Parent $OutFile
  if ($dir -and -not (Test-Path $dir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
  }

  $headers = Get-ApiHeaders
  # For private repos browser_download_url may need auth; API asset URL + Accept octet-stream is reliable.
  $downloadUri = $Uri
  if ($ApiAssetUrl -and (Get-GitHubToken)) {
    $downloadUri = $ApiAssetUrl
    $headers["Accept"] = "application/octet-stream"
  }

  $attempt = 0
  $lastError = $null
  while ($attempt -lt $script:MaxDownloadAttempts) {
    $attempt++
    try {
      $existing = 0L
      if (Test-Path $OutFile) {
        $existing = [long](Get-Item -LiteralPath $OutFile).Length
        if ($ExpectedSize -gt 0 -and $existing -eq $ExpectedSize) {
          Write-Info "Файл уже скачан полностью ($existing байт)."
          return $OutFile
        }
        if ($ExpectedSize -gt 0 -and $existing -gt $ExpectedSize) {
          Remove-Item -Force -LiteralPath $OutFile
          $existing = 0L
        }
      }

      Write-Info "Загрузка (попытка $attempt/$($script:MaxDownloadAttempts)): $downloadUri"
      if ($existing -gt 0) {
        Write-Info "Докачка с байта $existing…"
      }

      # Prefer HttpWebRequest for Range resume + progress (PS 5.1 compatible).
      $request = [System.Net.HttpWebRequest]::Create($downloadUri)
      $request.Method = "GET"
      $request.Timeout = $script:DownloadTimeoutSec * 1000
      $request.ReadWriteTimeout = $script:DownloadTimeoutSec * 1000
      $request.AllowAutoRedirect = $true
      $request.UserAgent = "jazz-scribe-updater"
      foreach ($key in $headers.Keys) {
        if ($key -eq "Accept") {
          $request.Accept = $headers[$key]
        } elseif ($key -eq "User-Agent") {
          $request.UserAgent = $headers[$key]
        } else {
          $request.Headers[$key] = $headers[$key]
        }
      }
      if ($existing -gt 0) {
        $request.AddRange($existing)
      }

      $response = $null
      try {
        $response = $request.GetResponse()
      } catch [System.Net.WebException] {
        # 416 Range Not Satisfiable → restart
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 416) {
          Remove-Item -Force -LiteralPath $OutFile -ErrorAction SilentlyContinue
          $existing = 0L
          continue
        }
        throw
      }

      $statusCode = [int]$response.StatusCode
      # If we asked for a Range but got 200, the server ignored it — rewrite from scratch.
      if ($existing -gt 0 -and $statusCode -eq 200) {
        Write-WarnRu "Сервер не поддержал докачку (HTTP 200 вместо 206) — скачиваю заново."
        $response.Dispose()
        Remove-Item -Force -LiteralPath $OutFile -ErrorAction SilentlyContinue
        $existing = 0L
        continue
      }

      $totalFromServer = [long]$response.ContentLength
      $total = if ($ExpectedSize -gt 0) {
        $ExpectedSize
      } elseif ($existing -gt 0 -and $totalFromServer -ge 0) {
        $existing + $totalFromServer
      } elseif ($totalFromServer -ge 0) {
        $totalFromServer
      } else {
        0L
      }

      $mode = if ($existing -gt 0) { [System.IO.FileMode]::Append } else { [System.IO.FileMode]::Create }
      $inStream = $response.GetResponseStream()
      $outStream = [System.IO.File]::Open($OutFile, $mode, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
      try {
        $buffer = New-Object byte[] (1024 * 256)
        $read = 0
        $downloaded = $existing
        $lastPct = -1
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        while (($read = $inStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
          $outStream.Write($buffer, 0, $read)
          $downloaded += $read
          if ($total -gt 0) {
            $pct = [int](($downloaded * 100L) / $total)
            if ($pct -ne $lastPct -and ($pct % 1 -eq 0) -and ($sw.ElapsedMilliseconds -gt 250 -or $pct -eq 100)) {
              $mb = [math]::Round($downloaded / 1MB, 1)
              $tmb = [math]::Round($total / 1MB, 1)
              Write-Progress -Activity "Загрузка jazz-scribe" -Status ("{0}% — {1} / {2} МБ" -f $pct, $mb, $tmb) -PercentComplete $pct
              $lastPct = $pct
              $sw.Restart()
            }
          } else {
            if ($sw.ElapsedMilliseconds -gt 1000) {
              $mb = [math]::Round($downloaded / 1MB, 1)
              Write-Progress -Activity "Загрузка jazz-scribe" -Status ("{0} МБ…" -f $mb) -PercentComplete -1
              $sw.Restart()
            }
          }
        }
      } finally {
        $outStream.Flush()
        $outStream.Dispose()
        if ($inStream) { $inStream.Dispose() }
        if ($response) { $response.Dispose() }
        Write-Progress -Activity "Загрузка jazz-scribe" -Completed
      }

      $finalSize = [long](Get-Item -LiteralPath $OutFile).Length
      if ($ExpectedSize -gt 0 -and $finalSize -ne $ExpectedSize) {
        throw "Неполный файл: $finalSize из $ExpectedSize байт"
      }
      Write-Info ("Скачано: {0:N0} байт ({1:N1} МБ)" -f $finalSize, ($finalSize / 1MB))
      return $OutFile
    } catch {
      $lastError = $_
      Write-WarnRu "Ошибка загрузки (попытка $attempt): $($_.Exception.Message)"
      Start-Sleep -Seconds ([Math]::Min(30, [Math]::Pow(2, $attempt)))
    }
  }
  throw "Не удалось скачать файл после $($script:MaxDownloadAttempts) попыток: $($lastError.Exception.Message)"
}

function Get-FileSha256Hex {
  param([string]$Path)
  $hash = Get-FileHash -LiteralPath $Path -Algorithm SHA256
  return $hash.Hash.ToLowerInvariant()
}

# --- Safe install / backup / rollback --------------------------------------

function Get-PreserveRelativePaths {
  return @(
    "models",
    "meetings",
    "logs",
    "runtime\browser",
    "runtime/browser",
    ".env"
  )
}

function Test-IsPreservedPath {
  param([string]$RelativePath)
  $rel = $RelativePath -replace '/', '\'
  $rel = $rel.TrimStart('\')
  foreach ($p in @(Get-PreserveRelativePaths)) {
    $pp = ($p -replace '/', '\').TrimStart('\')
    if ($rel -eq $pp) { return $true }
    if ($rel.StartsWith($pp + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  }
  # config files commonly customized
  if ($rel -eq "config.json" -or $rel -eq "jazz-scribe.config.json") { return $true }
  if ($rel.StartsWith("config\", [System.StringComparison]::OrdinalIgnoreCase) -and
      ($rel.EndsWith(".local.json", [System.StringComparison]::OrdinalIgnoreCase) -or
       $rel.EndsWith(".local.yaml", [System.StringComparison]::OrdinalIgnoreCase) -or
       $rel.EndsWith(".local.yml", [System.StringComparison]::OrdinalIgnoreCase))) {
    return $true
  }
  return $false
}

function Get-StagingRootContent {
  param([string]$ExtractDir)
  # Zip may contain files at root or inside a single top folder.
  $items = @(Get-ChildItem -LiteralPath $ExtractDir -Force)
  if ($items.Count -eq 1 -and $items[0].PSIsContainer) {
    $inner = $items[0].FullName
    if (Test-Path (Join-Path $inner "jazz-scribe.cmd")) { return $inner }
  }
  return $ExtractDir
}

function Expand-SafeArchive {
  <#
  .SYNOPSIS
    Распаковка zip с защитой от zip-slip (пути вне Destination / абсолютные / ..).
  #>
  param(
    [Parameter(Mandatory = $true)][string]$ZipPath,
    [Parameter(Mandatory = $true)][string]$Destination
  )
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $destFull = [System.IO.Path]::GetFullPath($Destination)
  # Normalize for cross-platform prefix checks (Windows '\', Linux/macOS '/').
  $destFullNorm = $destFull.Replace('/', '\').TrimEnd('\')
  if (-not (Test-Path -LiteralPath $destFull)) {
    New-Item -ItemType Directory -Force -Path $destFull | Out-Null
  }
  $archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $ZipPath).Path)
  try {
    foreach ($entry in $archive.Entries) {
      $name = $entry.FullName
      if ([string]::IsNullOrWhiteSpace($name)) { continue }
      # Normalize separators; reject absolute / drive / parent traversal.
      $norm = $name -replace '/', '\'
      if ($norm.StartsWith('\') -or $norm -match '^[A-Za-z]:') {
        throw "Небезопасный путь в архиве (абсолютный): $name"
      }
      $parts = $norm.Split('\') | Where-Object { $_ -ne '' }
      if ($parts | Where-Object { $_ -eq '..' }) {
        throw "Небезопасный путь в архиве (zip-slip ..): $name"
      }
      $target = [System.IO.Path]::GetFullPath((Join-Path $destFull ($parts -join [System.IO.Path]::DirectorySeparatorChar)))
      $targetNorm = $target.Replace('/', '\').TrimEnd('\')
      $destPrefix = $destFullNorm + '\'
      if ($targetNorm -ne $destFullNorm -and -not $targetNorm.StartsWith($destPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Небезопасный путь в архиве (вне каталога назначения): $name"
      }
      if ($name.EndsWith('/') -or $name.EndsWith('\')) {
        if (-not (Test-Path -LiteralPath $target)) {
          New-Item -ItemType Directory -Force -Path $target | Out-Null
        }
        continue
      }
      $parent = Split-Path -Parent $target
      if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
      }
      [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
    }
  } finally {
    $archive.Dispose()
  }
}

function Invoke-SafeUpdate {
  param(
    [string]$InstallDir,
    [string]$StagingRoot,
    [string]$NewVersion
  )

  $backupRoot = Join-Path $InstallDir (".update-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
  $manifest = New-Object System.Collections.Generic.List[object]
  $replaced = New-Object System.Collections.Generic.List[string]

  try {
    if (-not (Test-Path $InstallDir)) {
      New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    }

    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    Write-Info "Резервная копия заменяемых файлов: $backupRoot"

    $files = Get-ChildItem -LiteralPath $StagingRoot -Recurse -Force -File
    foreach ($file in $files) {
      $rel = $file.FullName.Substring($StagingRoot.Length).TrimStart('\', '/')
      if (Test-IsPreservedPath -RelativePath $rel) {
        Write-Info "Пропуск (пользовательские данные): $rel"
        continue
      }

      $dest = Join-Path $InstallDir $rel
      $destDir = Split-Path -Parent $dest
      if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
      }

      if (Test-Path -LiteralPath $dest) {
        $bak = Join-Path $backupRoot $rel
        $bakDir = Split-Path -Parent $bak
        if (-not (Test-Path $bakDir)) {
          New-Item -ItemType Directory -Force -Path $bakDir | Out-Null
        }
        Copy-Item -LiteralPath $dest -Destination $bak -Force
        $manifest.Add([pscustomobject]@{ Relative = $rel; Action = "replaced" }) | Out-Null
      } else {
        $manifest.Add([pscustomobject]@{ Relative = $rel; Action = "added" }) | Out-Null
      }

      Copy-Item -LiteralPath $file.FullName -Destination $dest -Force
      $replaced.Add($rel) | Out-Null
    }

    # Ensure preserve dirs exist
    foreach ($d in @("models", "meetings", "logs", "runtime\browser")) {
      $p = Join-Path $InstallDir $d
      if (-not (Test-Path $p)) {
        New-Item -ItemType Directory -Force -Path $p | Out-Null
      }
    }

    # Write VERSION marker for future updates
    Set-Content -Path (Join-Path $InstallDir "VERSION") -Value $NewVersion -Encoding ASCII -NoNewline

    # Persist backup manifest
    $manifestPath = Join-Path $backupRoot "manifest.json"
    ($manifest | ConvertTo-Json -Depth 4) | Set-Content -Path $manifestPath -Encoding UTF8

    Write-Info ("Установлено/обновлено файлов: {0}" -f $replaced.Count)
    return $backupRoot
  } catch {
    Write-WarnRu "Ошибка установки, откат… $($_.Exception.Message)"
    try {
      Invoke-Rollback -InstallDir $InstallDir -BackupRoot $backupRoot
    } catch {
      Write-WarnRu "Откат не удался полностью: $($_.Exception.Message)"
    }
    throw
  }
}

function Invoke-Rollback {
  param([string]$InstallDir, [string]$BackupRoot)
  if (-not (Test-Path $BackupRoot)) { return }
  $manifestPath = Join-Path $BackupRoot "manifest.json"
  if (-not (Test-Path $manifestPath)) {
    # Best-effort: copy everything back
    Get-ChildItem -LiteralPath $BackupRoot -Recurse -Force -File | ForEach-Object {
      if ($_.Name -eq "manifest.json") { return }
      $rel = $_.FullName.Substring($BackupRoot.Length).TrimStart('\', '/')
      $dest = Join-Path $InstallDir $rel
      $destDir = Split-Path -Parent $dest
      if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Force -Path $destDir | Out-Null }
      Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
    }
    return
  }
  $items = Get-Content -Path $manifestPath -Raw | ConvertFrom-Json
  foreach ($item in @($items)) {
    $rel = $item.Relative
    $dest = Join-Path $InstallDir $rel
    $bak = Join-Path $BackupRoot $rel
    if ($item.Action -eq "added") {
      if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue }
    } elseif (Test-Path -LiteralPath $bak) {
      $destDir = Split-Path -Parent $dest
      if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Force -Path $destDir | Out-Null }
      Copy-Item -LiteralPath $bak -Destination $dest -Force
    }
  }
}

# --- Main ------------------------------------------------------------------

function Main {
  Write-Step "jazz-scribe: обновление portable-сборки (Windows)"

  $install = Resolve-InstallDirectory -Requested $InstallDir
  $installed = Get-InstalledVersion -Dir $install
  $hasInstall = Test-LooksLikeInstall -Dir $install

  Write-Info "Каталог установки: $install"
  if (Test-LooksLikeSourceCheckout -Dir $install) {
    if ([string]::IsNullOrWhiteSpace($InstallDir)) {
      Exit-WithCode -Code 1 -Message ("Каталог '$install' похож на исходники репозитория, а не на portable-установку. " +
        "Укажите -InstallDir с путём к распакованному zip (например `%USERPROFILE%\Apps\jazz-scribe`).")
    }
    Write-WarnRu "Каталог похож на исходники репозитория. Продолжаю только потому, что -InstallDir задан явно."
  }
  if ($installed) {
    Write-Info "Установленная версия: $installed"
  } elseif ($hasInstall) {
    Write-Info "Установленная версия: неизвестна (нет VERSION / не удалось прочитать пакет)"
  } else {
    Write-Info "Установка ещё не найдена — будет создан новый каталог."
  }

  $tokenPresent = [bool](Get-GitHubToken)
  Write-Info ("Токен GitHub: " + $(if ($tokenPresent) { "задан (GITHUB_TOKEN/GH_TOKEN)" } else { "не задан (публичный доступ)" }))

  Write-Step "Запрос релиза на GitHub"
  try {
    $release = Get-TargetRelease -WantedVersion $Version -AllowPrerelease:$Prerelease
  } catch {
    $lookup = Format-ReleaseLookupError -Message $_.Exception.Message
    if ($lookup) {
      Exit-WithCode -Code 2 -Message $lookup
    }
    Exit-WithCode -Code 2 -Message (
      "Сеть/GitHub API: $($_.Exception.Message). " +
      "Проверьте интернет/прокси; для приватного репо задайте GITHUB_TOKEN (не в чат). " +
      "Повтор: scripts\update-jazz-scribe.cmd -DryRun"
    )
  }

  Write-Info "Найден релиз: $($release.Tag) (версия $($release.Version))"
  if ($release.Prerelease) { Write-WarnRu "Это pre-release." }
  Write-Info "Актив: $($release.AssetName) ($([math]::Round($release.Size/1MB, 1)) МБ)"

  $cmp = if ($installed) { Compare-SemVer -Left $installed -Right $release.Version } else { -1 }
  if ($cmp -eq 0 -and -not $Force) {
    Write-Host ""
    Write-Host "Уже установлена актуальная версия $($release.Version). Используйте -Force для переустановки."
    Exit-WithCode -Code 0
  }
  if ($cmp -gt 0 -and -not $Force) {
    Write-WarnRu "Установленная версия ($installed) новее релиза ($($release.Version)). Используйте -Force, чтобы понизить."
    Exit-WithCode -Code 0
  }

  Write-Host ""
  Write-Host ("План: {0} → {1}" -f ($(if ($installed) { $installed } else { "(нет)" }), $release.Version))
  Write-Host "Сохраняются: models/, meetings/, logs/, runtime/browser, .env и локальные конфиги."

  if ($DryRun) {
    Write-Host ""
    Write-Host "[DryRun] Загрузка и установка пропущены."
    Write-Host ("[DryRun] URL: {0}" -f $release.DownloadUrl)
    Exit-WithCode -Code 0
  }

  $work = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-update-" + [guid]::NewGuid().ToString("n"))
  New-Item -ItemType Directory -Force -Path $work | Out-Null
  $zipPath = Join-Path $work $release.AssetName
  $extractDir = Join-Path $work "extract"

  try {
    Write-Step "Загрузка архива"
    try {
      Invoke-DownloadFile -Uri $release.DownloadUrl -OutFile $zipPath -ExpectedSize ([long]$release.Size) -ApiAssetUrl $release.ApiAssetUrl | Out-Null
    } catch {
      Exit-WithCode -Code 2 -Message (
        "Загрузка zip не удалась: $($_.Exception.Message). " +
        "Повторите позже или скачайте jazz-scribe-*-win-x64.zip вручную из Releases."
      )
    }

    Write-Step "Проверка целостности"
    $actualSize = [long](Get-Item -LiteralPath $zipPath).Length
    if ($release.Size -gt 0 -and $actualSize -ne [long]$release.Size) {
      Exit-WithCode -Code 3 -Message (
        "Размер файла не совпал: $actualSize ≠ $($release.Size). " +
        "Удалите битый zip и повторите; проверьте прокси/антивирус."
      )
    }
    Write-Info ("Размер OK: {0:N0} байт" -f $actualSize)

    $expectedSha = $null
    try {
      $expectedSha = Resolve-ExpectedSha256 -ReleaseInfo $release
    } catch {
      Write-WarnRu "Checksum не получен: $($_.Exception.Message)"
    }
    if ($expectedSha) {
      Write-Info "Ожидаемый SHA256: $expectedSha"
      $actualSha = Get-FileSha256Hex -Path $zipPath
      Write-Info "Фактический SHA256: $actualSha"
      if ($actualSha -ne $expectedSha) {
        Exit-WithCode -Code 3 -Message (
          "SHA256 не совпал (файл повреждён или подменён). " +
          "Удалите скачанный zip и повторите update; не игнорируйте с -Force без проверки."
        )
      }
      Write-Info "SHA256 OK"
    } else {
      Write-WarnRu "SHA256 для актива не найден (нет digest и checksum-файла) — продолжаю только с проверкой размера."
    }

    Write-Step "Распаковка (zip-slip safe)"
    New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
    try {
      Expand-SafeArchive -ZipPath $zipPath -Destination $extractDir
    } catch {
      Exit-WithCode -Code 4 -Message "Не удалось распаковать архив: $($_.Exception.Message)"
    }
    $staging = Get-StagingRootContent -ExtractDir $extractDir
    if (-not (Test-Path (Join-Path $staging "jazz-scribe.cmd"))) {
      Exit-WithCode -Code 4 -Message "В архиве нет jazz-scribe.cmd (неверная структура)."
    }

    Write-Step "Установка поверх (с резервной копией)"
    try {
      $backup = Invoke-SafeUpdate -InstallDir $install -StagingRoot $staging -NewVersion $release.Version
      Write-Info "Резервная копия сохранена в: $backup"
    } catch {
      Exit-WithCode -Code 4 -Message "Установка не удалась: $($_.Exception.Message)"
    }

    if ($KeepZip) {
      $kept = Join-Path $install $release.AssetName
      Copy-Item -LiteralPath $zipPath -Destination $kept -Force
      Write-Info "Zip сохранён: $kept"
    }

    Write-Host ""
    Write-Host "Готово. Установлена версия $($release.Version) → $install"
    Write-Host "Проверка: jazz-scribe.cmd --self-check"
    Write-Host "Перед лайвом: jazz-scribe.cmd preflight  (памятка: docs\live-operator-runbook-ru.md)"
    Exit-WithCode -Code 0
  } finally {
    if (Test-Path $work) {
      try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } catch { }
    }
  }
}

# Dot-source / -WhatIf unit mode: export functions without running Main
if ($MyInvocation.InvocationName -ne '.' -and -not $env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT) {
  Main
}
