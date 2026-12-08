<#
.SYNOPSIS
  Скачивает свежую сборку jazz-scribe с GitHub Releases и распаковывает её.

.DESCRIPTION
  Первичная установка и ручное скачивание. В отличие от scripts/update-jazz-scribe.ps1
  этот скрипт не требует уже установленной копии: он берёт zip из последнего релиза,
  сверяет SHA256 и распаковывает в целевую папку.

  Нужен только встроенный Windows PowerShell 5.1. Права администратора не нужны.

.PARAMETER Version
  Конкретная версия, например 0.1.22. По умолчанию — последний опубликованный релиз.

.PARAMETER InstallDir
  Куда распаковать. По умолчанию %USERPROFILE%\Apps\jazz-scribe.

.PARAMETER Prerelease
  Разрешить пререлиз, если он новее стабильного.

.PARAMETER KeepZip
  Оставить скачанный zip рядом с распакованной папкой.

.PARAMETER DryRun
  Показать, что будет скачано, и выйти без записи на диск.

.EXAMPLE
  .\download-jazz-scribe.ps1

.EXAMPLE
  .\download-jazz-scribe.ps1 -Version 0.1.22 -InstallDir D:\Apps\jazz-scribe
#>
param(
  [string]$Version = "",
  [string]$InstallDir = "",
  [switch]$Prerelease,
  [switch]$KeepZip,
  [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:RepoOwner = "ca11mebaraka"
$script:RepoName = "jazz-scribe"
$script:AssetRegex = '^jazz-scribe-(?<ver>[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)-win-x64\.zip$'
$script:ApiTimeoutSec = 60
$script:DownloadTimeoutSec = 7200

function Write-Info([string]$Message) { Write-Host "[info] $Message" }
function Write-Step([string]$Message) { Write-Host ""; Write-Host "==> $Message" }
function Write-Err([string]$Message) { Write-Host "ОШИБКА: $Message" -ForegroundColor Red }

function Exit-WithCode {
  param([int]$Code, [string]$Message = "")
  if ($Message) {
    if ($Code -eq 0) { Write-Host $Message } else { Write-Err $Message }
  }
  exit $Code
}

# --- TLS / HTTP ------------------------------------------------------------

function Initialize-Tls {
  # Windows PowerShell 5.1 defaults to TLS 1.0 on some builds; GitHub rejects it.
  try {
    [Net.ServicePointManager]::SecurityProtocol = `
      [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  } catch {
    Write-Info "Не удалось выставить TLS 1.2 явно: $($_.Exception.Message)"
  }
}

function Get-ApiHeaders {
  $headers = @{
    "Accept"     = "application/vnd.github+json"
    "User-Agent" = "jazz-scribe-downloader"
  }
  $token = $env:JAZZ_GITHUB_TOKEN
  if ([string]::IsNullOrWhiteSpace($token)) { $token = $env:GITHUB_TOKEN }
  if (-not [string]::IsNullOrWhiteSpace($token)) {
    $headers["Authorization"] = "Bearer $token"
  }
  return $headers
}

function Invoke-GitHubJson {
  param([string]$Path)
  $uri = "https://api.github.com/repos/$($script:RepoOwner)/$($script:RepoName)$Path"
  try {
    return Invoke-RestMethod -Uri $uri -Headers (Get-ApiHeaders) -TimeoutSec $script:ApiTimeoutSec -UseBasicParsing
  } catch {
    # PowerShell 5.1: "The remote server returned an error: (404) Not Found."
    # PowerShell 7+:  "Response status code does not indicate success: 404 (Not Found)."
    $msg = $_.Exception.Message
    $status = $null
    if ($_.Exception.PSObject.Properties.Name -contains 'Response' -and $_.Exception.Response) {
      try { $status = [int]$_.Exception.Response.StatusCode } catch { $status = $null }
    }
    if (-not $status) {
      if ($msg -match '\((4\d\d|5\d\d)\)') { $status = [int]$Matches[1] }
      elseif ($msg -match '\b(4\d\d|5\d\d)\b\s*\(') { $status = [int]$Matches[1] }
    }

    if ($status -eq 404) {
      Exit-WithCode 1 ("На GitHub нет такого релиза (404). " +
        "Проверьте версию: $Path. Список релизов: " +
        "https://github.com/$($script:RepoOwner)/$($script:RepoName)/releases")
    }
    if ($status -eq 403 -or $msg -match 'rate limit') {
      Exit-WithCode 1 ("GitHub ограничил частоту запросов. Подождите несколько минут " +
        "или задайте переменную JAZZ_GITHUB_TOKEN с personal access token.")
    }
    if ($msg -match 'TLS|SSL|certificate') {
      Exit-WithCode 1 ("Не удалось установить защищённое соединение с GitHub: $msg " +
        "Проверьте, что Windows обновлена и системное время верное.")
    }
    Exit-WithCode 1 "Не удалось обратиться к GitHub API: $msg"
  }
}

# --- Release lookup --------------------------------------------------------

function Get-ReleaseInfo {
  param([string]$RequestedVersion, [switch]$AllowPrerelease)

  if ([string]::IsNullOrWhiteSpace($RequestedVersion)) {
    if ($AllowPrerelease) {
      # /latest skips prereleases; list and pick the newest one instead.
      $all = Invoke-GitHubJson "/releases?per_page=20"
      if (-not $all -or $all.Count -eq 0) { Exit-WithCode 1 "В репозитории нет опубликованных релизов." }
      $pick = $all | Where-Object { -not $_.draft } | Select-Object -First 1
    } else {
      $pick = Invoke-GitHubJson "/releases/latest"
    }
  } else {
    $tag = $RequestedVersion.Trim()
    if ($tag -notmatch '^v') { $tag = "v$tag" }
    $pick = Invoke-GitHubJson "/releases/tags/$tag"
  }

  if (-not $pick) { Exit-WithCode 1 "Релиз не найден." }
  if ($pick.draft) { Exit-WithCode 1 "Релиз $($pick.tag_name) — черновик, скачивать его нельзя." }

  $zip = $null
  foreach ($asset in $pick.assets) {
    if ($asset.name -match $script:AssetRegex) { $zip = $asset; break }
  }
  if (-not $zip) {
    Exit-WithCode 1 ("В релизе $($pick.tag_name) нет Windows-сборки. " +
      "Ожидался файл jazz-scribe-<версия>-win-x64.zip.")
  }

  $sum = $null
  foreach ($asset in $pick.assets) {
    if ($asset.name -eq ($zip.name + ".sha256")) { $sum = $asset; break }
  }

  return [pscustomobject]@{
    Tag       = $pick.tag_name
    Version   = ($zip.name -replace $script:AssetRegex, '${ver}')
    Published = $pick.published_at
    Notes     = $pick.html_url
    ZipName   = $zip.name
    ZipUrl    = $zip.browser_download_url
    ZipSize   = [int64]$zip.size
    SumName   = if ($sum) { $sum.name } else { $null }
    SumUrl    = if ($sum) { $sum.browser_download_url } else { $null }
  }
}

# --- Download --------------------------------------------------------------

function Format-Size {
  param([int64]$Bytes)
  if ($Bytes -ge 1GB) { return "{0:N2} ГиБ" -f ($Bytes / 1GB) }
  if ($Bytes -ge 1MB) { return "{0:N0} МиБ" -f ($Bytes / 1MB) }
  return "{0:N0} КБ" -f ($Bytes / 1KB)
}

function Invoke-DownloadFile {
  param([string]$Url, [string]$Destination, [string]$Label)

  $attempt = 0
  $maxAttempts = 5
  while ($attempt -lt $maxAttempts) {
    $attempt++
    try {
      if ($PSVersionTable.PSVersion.Major -ge 6) {
        # Progress bar is slow for 400 MiB; $ProgressPreference off is much faster.
        $old = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"
        try {
          Invoke-WebRequest -Uri $Url -OutFile $Destination -TimeoutSec $script:DownloadTimeoutSec -UseBasicParsing
        } finally {
          $ProgressPreference = $old
        }
      } else {
        $old = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"
        try {
          Invoke-WebRequest -Uri $Url -OutFile $Destination -TimeoutSec $script:DownloadTimeoutSec -UseBasicParsing
        } finally {
          $ProgressPreference = $old
        }
      }
      return
    } catch {
      if ($attempt -ge $maxAttempts) {
        Exit-WithCode 1 "Не удалось скачать $Label после $maxAttempts попыток: $($_.Exception.Message)"
      }
      $wait = [Math]::Min(30, 3 * $attempt)
      Write-Host "[warn] Попытка $attempt не удалась ($($_.Exception.Message)). Повтор через $wait с."
      Start-Sleep -Seconds $wait
    }
  }
}

function Get-FileSha256Hex {
  param([string]$Path)
  if (Get-Command Get-FileHash -ErrorAction SilentlyContinue) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
  }
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try {
    $stream = [System.IO.File]::OpenRead($Path)
    try {
      return ([System.BitConverter]::ToString($sha.ComputeHash($stream)) -replace '-', '').ToLowerInvariant()
    } finally { $stream.Dispose() }
  } finally { $sha.Dispose() }
}

# --- Main ------------------------------------------------------------------

Initialize-Tls

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
  $InstallDir = Join-Path $env:USERPROFILE "Apps\jazz-scribe"
}

Write-Step "Ищу релиз"
$release = Get-ReleaseInfo -RequestedVersion $Version -AllowPrerelease:$Prerelease
Write-Info "Версия:      $($release.Version)  (тег $($release.Tag))"
Write-Info "Опубликован: $($release.Published)"
Write-Info "Архив:       $($release.ZipName)  $((Format-Size $release.ZipSize))"
Write-Info "Куда:        $InstallDir"
if (-not $release.SumUrl) {
  Write-Info "Контрольная сумма в релизе не найдена — проверка SHA256 будет пропущена."
}
Write-Info "Заметки:     $($release.Notes)"

if ($DryRun) {
  Exit-WithCode 0 "DryRun: ничего не скачано и не распаковано."
}

$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-dl-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null

try {
  $zipPath = Join-Path $tempRoot $release.ZipName

  Write-Step "Скачиваю архив $((Format-Size $release.ZipSize))"
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  Invoke-DownloadFile -Url $release.ZipUrl -Destination $zipPath -Label $release.ZipName
  $sw.Stop()
  $actualSize = (Get-Item -LiteralPath $zipPath).Length
  if ($actualSize -ne $release.ZipSize) {
    Exit-WithCode 1 ("Размер архива не совпал: скачано $actualSize байт, в релизе $($release.ZipSize). " +
      "Скорее всего, скачивание оборвалось.")
  }
  $speed = if ($sw.Elapsed.TotalSeconds -gt 0) { $actualSize / $sw.Elapsed.TotalSeconds } else { 0 }
  Write-Info "Скачано за $([Math]::Round($sw.Elapsed.TotalSeconds,1)) с  ($(Format-Size ([int64]$speed))/с)"

  if ($release.SumUrl) {
    Write-Step "Проверяю SHA256"
    $sumPath = Join-Path $tempRoot $release.SumName
    Invoke-DownloadFile -Url $release.SumUrl -Destination $sumPath -Label $release.SumName
    $expected = ((Get-Content -LiteralPath $sumPath -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    if ($expected -notmatch '^[0-9a-f]{64}$') {
      Exit-WithCode 1 "Файл контрольной суммы повреждён: не похож на SHA256."
    }
    $actual = Get-FileSha256Hex -Path $zipPath
    if ($actual -ne $expected) {
      Exit-WithCode 1 ("SHA256 не совпал — архив повреждён или подменён.`n" +
        "  ожидалось: $expected`n  получено:  $actual")
    }
    Write-Info "SHA256 совпал: $actual"
  }

  Write-Step "Распаковываю в $InstallDir"
  if (Test-Path -LiteralPath $InstallDir) {
    $existingVersion = $null
    $versionFile = Join-Path $InstallDir "VERSION"
    if (Test-Path -LiteralPath $versionFile) {
      $existingVersion = (Get-Content -LiteralPath $versionFile -TotalCount 1).Trim()
    }
    if ($existingVersion) {
      Write-Info "В папке уже есть jazz-scribe $existingVersion."
      Write-Info "Для обновления с сохранением .env и meetings используйте scripts\update-jazz-scribe.cmd"
      Write-Info "внутри установленной папки — он делает резервную копию и не трогает ваши данные."
      Exit-WithCode 1 ("Папка $InstallDir уже содержит установку. " +
        "Запустите обновление из неё или укажите другой -InstallDir.")
    }
  }

  New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
  Expand-Archive -LiteralPath $zipPath -DestinationPath $InstallDir -Force

  $manifest = Join-Path $InstallDir "VERSION"
  if (-not (Test-Path -LiteralPath $manifest)) {
    Exit-WithCode 1 ("После распаковки в $InstallDir нет файла VERSION. " +
      "Архив не похож на сборку jazz-scribe.")
  }
  $unpackedVersion = (Get-Content -LiteralPath $manifest -TotalCount 1).Trim()
  if ($unpackedVersion -ne $release.Version) {
    Exit-WithCode 1 "Версия в архиве ($unpackedVersion) не совпала с ожидаемой ($($release.Version))."
  }

  if ($KeepZip) {
    $keepPath = Join-Path $InstallDir $release.ZipName
    Copy-Item -LiteralPath $zipPath -Destination $keepPath -Force
    Write-Info "Архив сохранён: $keepPath"
    if ($release.SumUrl) {
      Copy-Item -LiteralPath $sumPath -Destination ($keepPath + ".sha256") -Force
    }
  }

  Write-Step "Готово"
  Write-Host "jazz-scribe $unpackedVersion распакован в:"
  Write-Host "  $InstallDir"
  Write-Host ""
  Write-Host "Дальше:"
  Write-Host "  cd `"$InstallDir`""
  if (-not (Test-Path -LiteralPath (Join-Path $InstallDir ".env"))) {
    Write-Host "  copy .env.example .env      # заполните JAZZ_SDK_KEY и комнату"
    Write-Host "  notepad .env"
  }
  Write-Host "  jazz-scribe.cmd --self-check"
  Write-Host "  jazz-scribe.cmd doctor"
  Write-Host "  jazz-scribe.cmd fetch-models --profile balanced"
  Write-Host "  jazz-scribe.cmd live"
  Write-Host ""
  Write-Host "Обновления потом: scripts\update-jazz-scribe.cmd"
  exit 0
} finally {
  if (Test-Path -LiteralPath $tempRoot) {
    Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
  }
}
