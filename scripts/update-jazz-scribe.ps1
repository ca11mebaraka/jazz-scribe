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

.PARAMETER Mode
  Канал обновления: auto (по умолчанию) | full | logic | logic-chain.
  auto — совместимый logic-пакет если есть, иначе full.
  full — только полный zip.
  logic — только logic-zip (ошибка при несовместимости, без silent fallback).
  logic-chain — то же, что logic + -AllowChain (цепочка base_version).

.PARAMETER LogicZip
  Локальный путь к *-win-x64-logic.zip (офлайн / QA). Только с -Mode logic / logic-chain.
  Несколько путей: массив или список через ';'. Каталог — все *-win-x64-logic.zip внутри.
  Пропускает GitHub API и скачивание; проверка манифеста/fingerprint/атомарный apply — как обычно.

.PARAMETER AllowChain
  Разрешить цепочку logic-пакетов, если installed < base_version цели.
  План по метаданным до загрузки zip; лимит MaxLogicChainSteps (3). Без флага — EXIT 5 как раньше.

.PARAMETER AllowInsecureNoChecksum
  Разрешить продолжение без digest/SHA256SUMS (только size). По умолчанию отказ (exit 3).
  Не рекомендуется; логируется красным предупреждением.

.EXAMPLE
  .\scripts\update-jazz-scribe.cmd

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\update-jazz-scribe.ps1 -InstallDir "$env:USERPROFILE\Apps\jazz-scribe" -DryRun

  .EXAMPLE
  .\scripts\update-jazz-scribe.cmd -Mode logic -Version 0.1.27

.EXAMPLE
  .\scripts\update-jazz-scribe.cmd -Mode logic -AllowChain -Version 0.1.29

.NOTES
  Коды выхода:
    0  — успех (обновлено или уже актуальная версия)
    1  — ошибка аргументов / общая
    2  — сеть / GitHub API
    3  — несовпадение размера или SHA256
    4  — ошибка распаковки / установки / отката
    5  — несовместимый logic (fingerprint / schema / base_version / цепочка) при -Mode logic
#>
[CmdletBinding()]
param(
  [string]$InstallDir = "",
  [string]$Version = "",
  [switch]$Force,
  [switch]$DryRun,
  [switch]$KeepZip,
  [switch]$Prerelease,
  [ValidateSet("auto", "full", "logic", "logic-chain")][string]$Mode = "auto",
  [string[]]$LogicZip = @(),
  [switch]$AllowChain,
  [switch]$AllowInsecureNoChecksum
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:RepoOwner = "ca11mebaraka"
$script:RepoName = "jazz-scribe"
$script:AssetRegex = '^jazz-scribe-(?<ver>[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)-win-x64\.zip$'
$script:LogicAssetRegex = '^jazz-scribe-(?<ver>[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)-win-x64-logic\.zip$'
$script:LogicManifestSchemaMax = 1
# Максимум logic-пакетов в одной цепочке (-AllowChain / -Mode logic-chain).
$script:MaxLogicChainSteps = 3
$script:DownloadTimeoutSec = 7200
$script:MaxDownloadAttempts = 5
$script:ApiTimeoutSec = 120
# Счётчик загрузок zip (тесты: план отказался — должно остаться 0).
$script:LogicZipDownloadCount = 0
# B3: лимиты распаковки (zip bomb); сжатый logic-zip дополнительно ≤ 32 MiB на verify.
$script:MaxZipUncompressedBytes = 128L * 1024L * 1024L
$script:MaxZipEntries = 5000
$script:WinReservedNames = @(
  'con', 'prn', 'aux', 'nul',
  'com1', 'com2', 'com3', 'com4', 'com5', 'com6', 'com7', 'com8', 'com9',
  'lpt1', 'lpt2', 'lpt3', 'lpt4', 'lpt5', 'lpt6', 'lpt7', 'lpt8', 'lpt9'
)

# path-size-v1 twin (без внешних зависимостей)
$script:FingerprintScript = Join-Path $PSScriptRoot "runtime_fingerprint.ps1"
if (Test-Path -LiteralPath $script:FingerprintScript) {
  . $script:FingerprintScript
} else {
  Write-Warning "Не найден runtime_fingerprint.ps1 рядом с updater — logic fingerprint gate ограничен."
}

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
  # Under Pester (dot-source import) bare exit aborts the whole suite (Pester 5 marks
  # remaining Its failed). Throw so callers can Should -Throw and the run continues.
  if ($env:JAZZ_SCRIBE_UPDATE_TEST_IMPORT) {
    if ($Code -ne 0) {
      throw ("Exit-WithCode {0}: {1}" -f $Code, $Message)
    }
    return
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

function Find-LogicZipAsset {
  param($Assets)
  if ($null -eq $Assets) { return $null }
  foreach ($a in @($Assets)) {
    if ($a.name -match $script:LogicAssetRegex) { return $a }
  }
  return $null
}

function Resolve-UpdateChannel {
  <#
  .SYNOPSIS
    Выбор канала full / logic / logic-candidate по -Mode и наличию установки/актива.
    Возвращает hashtable @{ Channel = string; Reason = string }.
    Channel: full | logic | logic-candidate | none
  #>
  param(
    [ValidateSet("auto", "full", "logic", "logic-chain")][string]$Mode,
    [bool]$LogicAssetPresent,
    [bool]$HasInstall,
    [string]$InstalledVersion
  )
  if ($Mode -eq "full") {
    return @{ Channel = "full"; Reason = "режим full" }
  }
  if ($Mode -eq "logic" -or $Mode -eq "logic-chain") {
    if (-not $LogicAssetPresent) {
      return @{ Channel = "none"; Reason = "нет logic-актива"; Code = 5 }
    }
    return @{ Channel = "logic"; Reason = "режим logic" }
  }
  # auto
  if ($LogicAssetPresent -and $HasInstall -and -not [string]::IsNullOrWhiteSpace($InstalledVersion)) {
    return @{ Channel = "logic-candidate"; Reason = "есть logic и известна VERSION" }
  }
  if (-not $LogicAssetPresent) {
    return @{ Channel = "full"; Reason = "Logic-актив отсутствует — канал full" }
  }
  if ([string]::IsNullOrWhiteSpace($InstalledVersion)) {
    return @{ Channel = "full"; Reason = "Версия установки неизвестна — канал full (logic требует VERSION)" }
  }
  return @{ Channel = "full"; Reason = "Нет portable-установки — канал full" }
}

function New-AssetReleaseInfo {
  param($ReleaseInfo, $Asset)
  if ($null -eq $Asset) { return $null }
  $norm = $null
  if ($Asset.name -match $script:LogicAssetRegex) { $norm = $Matches['ver'] }
  elseif ($Asset.name -match $script:AssetRegex) { $norm = $Matches['ver'] }
  if (-not $norm) { $norm = $ReleaseInfo.Version }
  return @{
    Tag          = $ReleaseInfo.Tag
    Version      = $norm
    Prerelease   = $ReleaseInfo.Prerelease
    AssetName    = [string]$Asset.name
    DownloadUrl  = [string]$Asset.browser_download_url
    Size         = [long]$Asset.size
    Digest       = $(if ($Asset.PSObject.Properties.Name -contains "digest") { [string]$Asset.digest } else { "" })
    ApiAssetUrl  = [string]$Asset.url
    ReleaseBody  = $ReleaseInfo.ReleaseBody
    Assets       = $ReleaseInfo.Assets
  }
}

function Test-IsSafeLogicRelPath {
  param([string]$Path)
  if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
  if ($Path.IndexOf([char]0) -ge 0) { return $false }
  # N2: не Trim() до проверки хвоста сегментов
  $p = $Path.Replace('\', '/')
  if ($p -eq "" -or $p -eq "." -or $p -eq "/") { return $false }
  if ($p.StartsWith('/') -or $p.StartsWith('\\') -or $p.StartsWith('//')) { return $false }
  if ($p -match '^[A-Za-z]:') { return $false }
  $parts = @($p.Split('/') | Where-Object { $_ -ne '' -and $_ -ne '.' })
  if ($parts.Count -eq 0) { return $false }
  foreach ($part in $parts) {
    if ($part -eq '..') { return $false }
    if ($part.Contains(':')) { return $false }  # NTFS ADS
    if ($part.EndsWith(' ') -or $part.EndsWith('.')) { return $false }
    $stem = ($part.Split('.', 2)[0]).ToLowerInvariant()
    if ($script:WinReservedNames -contains $stem) { return $false }
  }
  return $true
}

function Test-IsLogicProtectedPath {
  <#
  .SYNOPSIS
    B1: пути, которые logic не может писать/удалять (user data + runtime вне overlay).
  #>
  param([string]$RelativePath)
  if (Test-IsPreservedPath -RelativePath $RelativePath) { return $true }
  $n = ($RelativePath -replace '\\', '/').Trim().TrimStart('/').ToLowerInvariant()
  if ($n -eq '.env' -or $n.StartsWith('.env/')) { return $true }
  if ($n -eq 'meetings' -or $n.StartsWith('meetings/')) { return $true }
  if ($n -eq 'logs' -or $n.StartsWith('logs/')) { return $true }
  if ($n -eq 'models' -or ($n.StartsWith('models/') -and $n -ne 'models/manifest.json')) { return $true }
  if ($n -eq 'runtime' -or $n.StartsWith('runtime/')) {
    # product overlay разрешён
    if ($n -match '^runtime/python/lib/site-packages/jazz_scribe(/|$)') { return $false }
    if ($n -match '^runtime/python/lib/site-packages/jazz_scribe-[^/]*\.dist-info(/|$)') { return $false }
    if ($n -match '^runtime/python/lib/site-packages/__editable__\.[^/]*jazz_scribe') { return $false }
    return $true
  }
  return $false
}

function Test-IsBackupRootSafe {
  param(
    [string]$InstallDir,
    [string]$BackupRoot
  )
  if ([string]::IsNullOrWhiteSpace($BackupRoot)) { return $false }
  $installFull = [System.IO.Path]::GetFullPath($InstallDir).Replace('/', '\').TrimEnd('\')
  $bakFull = [System.IO.Path]::GetFullPath($BackupRoot).Replace('/', '\').TrimEnd('\')
  $prefix = $installFull + '\'
  if (-not $bakFull.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    return $false
  }
  $leaf = Split-Path -Leaf $bakFull
  # Допускаем суффикс -xxxxxxxx (guid), чтобы шаги цепочки в одну секунду не делили каталог.
  if ($leaf -notmatch '^\.update-backup-\d{8}-\d{6}(-[0-9a-f]{8})?$') {
    return $false
  }
  return $true
}

function ConvertTo-LogicRelPath {
  param([string]$Path)
  $p = $Path.Replace('\', '/').Trim().TrimStart('/')
  while ($p.StartsWith('./')) { $p = $p.Substring(2) }
  return $p
}

function Write-UpdateInProgressMarker {
  param(
    [string]$InstallDir,
    [string]$Phase,
    [string]$TargetVersion,
    [string]$BackupRoot,
    [int]$FilesTotal = 0,
    [int]$FilesApplied = 0,
    $Chain = $null
  )
  $marker = Join-Path $InstallDir ".update-in-progress.json"
  $started = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
  # PS 5.1: без null-coalescing / ternary — собираем объект явно.
  $modeVal = "logic"
  if ($null -ne $Chain) { $modeVal = "logic-chain" }
  $obj = [ordered]@{
    phase          = $Phase
    mode           = $modeVal
    target_version = $TargetVersion
    backup_root    = $BackupRoot
    started_utc    = $started
    files_total    = $FilesTotal
    files_applied  = $FilesApplied
  }
  if ($null -ne $Chain) {
    $obj["chain"] = $Chain
  }
  $json = ($obj | ConvertTo-Json -Depth 6)
  $enc = New-Object System.Text.UTF8Encoding $false
  [System.IO.File]::WriteAllText($marker, $json, $enc)
  return $marker
}

function Remove-UpdateInProgressMarker {
  param([string]$InstallDir)
  $marker = Join-Path $InstallDir ".update-in-progress.json"
  if (Test-Path -LiteralPath $marker) {
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
  }
}

function Get-LogicChainBackupRootsFromMarker {
  param($MarkerDoc)
  $roots = New-Object System.Collections.Generic.List[string]
  if ($null -eq $MarkerDoc) { return @() }
  $modeVal = ""
  if ($MarkerDoc.PSObject.Properties.Name -contains "mode") {
    $modeVal = [string]$MarkerDoc.mode
  }
  if ($modeVal -eq "logic-chain" -and ($MarkerDoc.PSObject.Properties.Name -contains "chain")) {
    $chain = $MarkerDoc.chain
    if ($null -ne $chain -and ($chain.PSObject.Properties.Name -contains "step_backups")) {
      foreach ($b in @($chain.step_backups)) {
        if (-not [string]::IsNullOrWhiteSpace([string]$b)) {
          [void]$roots.Add([string]$b)
        }
      }
    }
  }
  if ($MarkerDoc.PSObject.Properties.Name -contains "backup_root") {
    $br = [string]$MarkerDoc.backup_root
    if (-not [string]::IsNullOrWhiteSpace($br)) {
      $found = $false
      foreach ($existing in @($roots)) {
        if ($existing -eq $br) { $found = $true; break }
      }
      if (-not $found) { [void]$roots.Add($br) }
    }
  }
  return @($roots)
}

function Invoke-LogicChainRollback {
  <#
  .SYNOPSIS
    Обратный откат step_backups к состоянию до начала цепочки.
  #>
  param(
    [string]$InstallDir,
    [string[]]$StepBackups
  )
  if ($null -eq $StepBackups -or $StepBackups.Count -eq 0) { return }
  $i = $StepBackups.Count - 1
  while ($i -ge 0) {
    $bak = $StepBackups[$i]
    if (-not [string]::IsNullOrWhiteSpace($bak) -and (Test-Path -LiteralPath $bak)) {
      if (-not (Test-IsBackupRootSafe -InstallDir $InstallDir -BackupRoot $bak)) {
        throw "backup_root цепочки вне InstallDir или с недопустимым именем: $bak"
      }
      Write-Info ("Откат цепочки шаг backup [{0}]: {1}" -f $i, $bak)
      Invoke-Rollback -InstallDir $InstallDir -BackupRoot $bak
    }
    $i--
  }
}

function Repair-IncompleteUpdate {
  param([string]$InstallDir)
  $marker = Join-Path $InstallDir ".update-in-progress.json"
  if (-not (Test-Path -LiteralPath $marker)) { return }
  Write-WarnRu "Обнаружен маркер незавершённого обновления: $marker"
  try {
    $raw = Get-Content -LiteralPath $marker -Raw -Encoding UTF8
    $doc = $raw | ConvertFrom-Json
  } catch {
    Exit-WithCode -Code 4 -Message (
      "Повреждён .update-in-progress.json. Восстановите из .update-backup-* вручную " +
      "или поставьте full-zip, затем удалите маркер."
    )
  }
  $backupRoots = @(Get-LogicChainBackupRootsFromMarker -MarkerDoc $doc)
  if ($backupRoots.Count -gt 0) {
    $safeRoots = New-Object System.Collections.Generic.List[string]
    foreach ($backupRoot in $backupRoots) {
      if (-not (Test-Path -LiteralPath $backupRoot)) { continue }
      if (-not (Test-IsBackupRootSafe -InstallDir $InstallDir -BackupRoot $backupRoot)) {
        Exit-WithCode -Code 4 -Message (
          "backup_root в маркере вне каталога установки или с недопустимым именем: $backupRoot. " +
          "Откат не выполнен. Проверьте .update-backup-* вручную, затем удалите маркер."
        )
      }
      [void]$safeRoots.Add($backupRoot)
    }
    if ($safeRoots.Count -gt 0) {
      Write-Info ("Автооткат незавершённого обновления ({0} backup)" -f $safeRoots.Count)
      try {
        Invoke-LogicChainRollback -InstallDir $InstallDir -StepBackups (ConvertFrom-GenericList -List $safeRoots)
        Remove-UpdateInProgressMarker -InstallDir $InstallDir
        Write-WarnRu "Восстановлено незавершённое обновление; повторите update."
      } catch {
        Exit-WithCode -Code 4 -Message (
          "Автооткат не удался: $($_.Exception.Message). " +
          "Восстановите из .update-backup-* вручную или поставьте full-zip."
        )
      }
      return
    }
  }
  Exit-WithCode -Code 4 -Message (
    "Есть .update-in-progress.json, но backup отсутствует. " +
    "Не трогаю файлы установки. Восстановите из .update-backup-* или поставьте full-zip, " +
    "затем удалите маркер."
  )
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

function Test-IsHttpsUri {
  param([string]$Uri)
  if ([string]::IsNullOrWhiteSpace($Uri)) { return $false }
  try {
    $u = [Uri]$Uri
    return ($u.Scheme -eq 'https')
  } catch {
    return $false
  }
}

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
  # N8: только HTTPS (в т.ч. после ручных redirect).
  if (-not (Test-IsHttpsUri -Uri $downloadUri)) {
    throw "Запрещена загрузка по не-HTTPS URI: $downloadUri"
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
      # N8: AllowAutoRedirect=false — только ручной переход на https Location.
      $request = [System.Net.HttpWebRequest]::Create($downloadUri)
      $request.Method = "GET"
      $request.Timeout = $script:DownloadTimeoutSec * 1000
      $request.ReadWriteTimeout = $script:DownloadTimeoutSec * 1000
      $request.AllowAutoRedirect = $false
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
        # Некоторые 3xx приходят как WebException
        if ($_.Exception.Response) {
          $redirCode = [int]$_.Exception.Response.StatusCode
          if ($redirCode -ge 300 -and $redirCode -lt 400) {
            $loc = $_.Exception.Response.Headers['Location']
            $_.Exception.Response.Close()
            if ([string]::IsNullOrWhiteSpace($loc)) {
              throw "Redirect без Location ($redirCode)"
            }
            if (-not [System.Uri]::IsWellFormedUriString($loc, [System.UriKind]::Absolute)) {
              $loc = ([System.Uri]([System.Uri]$downloadUri, $loc)).AbsoluteUri
            }
            if (-not (Test-IsHttpsUri -Uri $loc)) {
              throw "Redirect на не-HTTPS запрещён: $loc"
            }
            $downloadUri = $loc
            continue
          }
        }
        throw
      }

      $statusCode = [int]$response.StatusCode
      if ($statusCode -ge 300 -and $statusCode -lt 400) {
        $loc = $response.Headers['Location']
        $response.Dispose()
        if ([string]::IsNullOrWhiteSpace($loc)) {
          throw "Redirect без Location ($statusCode)"
        }
        if (-not [System.Uri]::IsWellFormedUriString($loc, [System.UriKind]::Absolute)) {
          $loc = ([System.Uri]([System.Uri]$downloadUri, $loc)).AbsoluteUri
        }
        if (-not (Test-IsHttpsUri -Uri $loc)) {
          throw "Redirect на не-HTTPS запрещён: $loc"
        }
        $downloadUri = $loc
        continue
      }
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
    "runtime\ollama",
    "runtime/ollama",
    ".env"
  )
}

function Get-FullUpdateManagedRoots {
  <#
  .SYNOPSIS
    Каталоги full-zip, которые после обновления должны совпасть с эталоном staging
    (orphans вне zip удаляются). Не включает пользовательские данные / ollama.
  #>
  return @(
    "runtime\python",
    "runtime\node",
    "bridge",
    "scripts",
    "docs",
    "prompts",
    "packaging",
    "requirements"
  )
}

function Test-IsUpdaterMetaPath {
  param([string]$RelativePath)
  $rel = ($RelativePath -replace '/', '\').TrimStart('\')
  if ($rel -eq ".update-in-progress.json") { return $true }
  if ($rel.StartsWith(".update-backup-", [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  if ($rel.StartsWith(".ollama-staging", [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  if ($rel.StartsWith(".ollama-downloads", [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  return $false
}

function Test-IsPreservedPath {
  param([string]$RelativePath)
  $rel = $RelativePath -replace '/', '\'
  $rel = $rel.TrimStart('\')
  if (Test-IsUpdaterMetaPath -RelativePath $rel) { return $true }
  foreach ($p in @(Get-PreserveRelativePaths)) {
    $pp = ($p -replace '/', '\').TrimStart('\')
    if ($rel -eq $pp) { return $true }
    if ($rel.StartsWith($pp + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  }
  # config files commonly customized
  if ($rel -eq "config.json" -or $rel -eq "jazz-scribe.config.json") { return $true }
  # User-edited flat glossary map / selftest thresholds: do not overwrite.
  # Builtin packs under config\glossaries\ are NOT preserved (refresh from zip).
  if ($rel -eq "config\asr_glossary.toml") { return $true }
  if ($rel -eq "config\selftest.toml") { return $true }
  if ($rel.StartsWith("config\", [System.StringComparison]::OrdinalIgnoreCase) -and
      ($rel.EndsWith(".local.json", [System.StringComparison]::OrdinalIgnoreCase) -or
       $rel.EndsWith(".local.yaml", [System.StringComparison]::OrdinalIgnoreCase) -or
       $rel.EndsWith(".local.yml", [System.StringComparison]::OrdinalIgnoreCase))) {
    return $true
  }
  return $false
}

function Test-IsUnderFullUpdateManagedRoot {
  param([string]$RelativePath)
  $rel = ($RelativePath -replace '/', '\').TrimStart('\')
  foreach ($root in @(Get-FullUpdateManagedRoots)) {
    $rr = ($root -replace '/', '\').TrimStart('\')
    if ($rel -eq $rr) { return $true }
    if ($rel.StartsWith($rr + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
  }
  return $false
}

function Test-IsReparseItem {
  param([Parameter(Mandatory = $true)]$Item)
  return [bool]($Item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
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
    Распаковка zip с защитой от zip-slip и zip-bomb (B3).
  #>
  param(
    [Parameter(Mandatory = $true)][string]$ZipPath,
    [Parameter(Mandatory = $true)][string]$Destination,
    [long]$MaxUncompressedBytes = 0,
    [int]$MaxEntries = 0
  )
  if ($MaxUncompressedBytes -le 0) { $MaxUncompressedBytes = $script:MaxZipUncompressedBytes }
  if ($MaxEntries -le 0) { $MaxEntries = $script:MaxZipEntries }
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $destFull = [System.IO.Path]::GetFullPath($Destination)
  $destFullNorm = $destFull.Replace('/', '\').TrimEnd('\')
  if (-not (Test-Path -LiteralPath $destFull)) {
    New-Item -ItemType Directory -Force -Path $destFull | Out-Null
  }
  $archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $ZipPath).Path)
  try {
    $fileEntries = @($archive.Entries | Where-Object {
      -not ([string]::IsNullOrWhiteSpace($_.FullName)) -and
      -not ($_.FullName.EndsWith('/') -or $_.FullName.EndsWith('\'))
    })
    if ($fileEntries.Count -gt $MaxEntries) {
      throw "Слишком много файлов в zip: $($fileEntries.Count) > $MaxEntries (zip bomb?)"
    }
    $declaredTotal = 0L
    foreach ($e in $fileEntries) {
      $declaredTotal += [int64]$e.Length
      if ($declaredTotal -gt $MaxUncompressedBytes) {
        throw "Заявленный uncompressed размер zip > $MaxUncompressedBytes байт (zip bomb?)"
      }
    }
    $writtenTotal = 0L
    foreach ($entry in $archive.Entries) {
      $name = $entry.FullName
      if ([string]::IsNullOrWhiteSpace($name)) { continue }
      $norm = $name -replace '/', '\'
      if ($norm.StartsWith('\') -or $norm -match '^[A-Za-z]:') {
        throw "Небезопасный путь в архиве (абсолютный): $name"
      }
      $parts = @($norm.Split('\') | Where-Object { $_ -ne '' })
      if ($parts | Where-Object { $_ -eq '..' }) {
        throw "Небезопасный путь в архиве (zip-slip ..): $name"
      }
      foreach ($part in $parts) {
        if ($part.Contains(':') -or $part.EndsWith(' ') -or $part.EndsWith('.')) {
          throw "Небезопасный сегмент пути в архиве: $name"
        }
        $stem = ($part.Split('.', 2)[0]).ToLowerInvariant()
        if ($script:WinReservedNames -contains $stem) {
          throw "Зарезервированное имя в архиве: $name"
        }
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
      $declared = [int64]$entry.Length
      if (($writtenTotal + $declared) -gt $MaxUncompressedBytes) {
        throw "Превышен лимит распаковки $MaxUncompressedBytes байт (zip bomb?)"
      }
      [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
      # -Force: на Unix pwsh имена с ведущей «.» (напр. .env.example) скрыты без -Force
      # → Get-Item бросает «Could not find item» и logic-распаковка падает (exit 4).
      $actual = [int64](Get-Item -LiteralPath $target -Force).Length
      if ($actual -ne $declared) {
        throw "Размер после распаковки не совпал с заявленным для $name : $actual ≠ $declared"
      }
      $writtenTotal += $actual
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
  $stagingRelSet = New-Object 'System.Collections.Generic.HashSet[string]' (
    [System.StringComparer]::OrdinalIgnoreCase
  )

  try {
    if (-not (Test-Path $InstallDir)) {
      New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    }

    $installFull = [System.IO.Path]::GetFullPath($InstallDir)

    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    Write-Info "Резервная копия заменяемых файлов: $backupRoot"

    $files = Get-ChildItem -LiteralPath $StagingRoot -Recurse -Force -File
    foreach ($file in $files) {
      $rel = $file.FullName.Substring($StagingRoot.Length).TrimStart('\', '/')
      $relNorm = ($rel -replace '/', '\')
      [void]$stagingRelSet.Add($relNorm)
      if (Test-IsPreservedPath -RelativePath $relNorm) {
        Write-Info "Пропуск (пользовательские данные): $relNorm"
        continue
      }

      $dest = Join-Path $InstallDir $relNorm
      $destDir = Split-Path -Parent $dest
      if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
      }

      if (Test-Path -LiteralPath $dest) {
        $bak = Join-Path $backupRoot $relNorm
        $bakDir = Split-Path -Parent $bak
        if (-not (Test-Path $bakDir)) {
          New-Item -ItemType Directory -Force -Path $bakDir | Out-Null
        }
        Copy-Item -LiteralPath $dest -Destination $bak -Force
        $manifest.Add([pscustomobject]@{ Relative = $relNorm; Action = "replaced" }) | Out-Null
      } else {
        $manifest.Add([pscustomobject]@{ Relative = $relNorm; Action = "added" }) | Out-Null
      }

      Copy-Item -LiteralPath $file.FullName -Destination $dest -Force
      $replaced.Add($relNorm) | Out-Null
    }

    # Orphan cleanup: files under managed roots that are not in the new zip layout
    # (classic merge left numpy 2.x debris after pin to 1.26.x — see SAV-144).
    # Fail-closed on ReparsePoint/junction: GetFullPath does not expand them, and
    # Get-ChildItem -Recurse on Windows PowerShell 5.1 follows junctions into
    # targets outside InstallDir (parity with Invoke-LogicUpdate / fingerprint).
    $orphanRels = New-Object System.Collections.Generic.List[string]
    foreach ($managedRoot in @(Get-FullUpdateManagedRoots)) {
      $rootPath = Join-Path $installFull (($managedRoot -replace '/', '\'))
      if (-not (Test-Path -LiteralPath $rootPath)) { continue }
      $rootItem = Get-Item -LiteralPath $rootPath -Force
      if (Test-IsReparseItem -Item $rootItem) {
        throw ("symlink/reparse/junction в managed root при orphan cleanup запрещён: {0}" -f $managedRoot)
      }
      $stack = New-Object System.Collections.Generic.Stack[string]
      $stack.Push($rootPath)
      while ($stack.Count -gt 0) {
        $current = $stack.Pop()
        $children = @(Get-ChildItem -LiteralPath $current -Force -ErrorAction SilentlyContinue)
        foreach ($child in $children) {
          if (Test-IsReparseItem -Item $child) {
            $relBad = $child.FullName.Substring($installFull.Length).TrimStart('\', '/')
            $relBad = ($relBad -replace '/', '\')
            throw ("symlink/reparse/junction при orphan cleanup запрещён: {0}" -f $relBad)
          }
          if ($child.PSIsContainer) {
            $stack.Push($child.FullName)
            continue
          }
          $full = [System.IO.Path]::GetFullPath($child.FullName)
          $prefix = $installFull.TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
          if (-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase) -and
              $full -ne $installFull) {
            throw "orphan path outside InstallDir: $full"
          }
          $relNorm = $full.Substring($installFull.Length).TrimStart('\', '/')
          $relNorm = ($relNorm -replace '/', '\')
          if (-not (Test-IsUnderFullUpdateManagedRoot -RelativePath $relNorm)) { continue }
          if (Test-IsPreservedPath -RelativePath $relNorm) { continue }
          if ($stagingRelSet.Contains($relNorm)) { continue }

          $bak = Join-Path $backupRoot $relNorm
          $bakDir = Split-Path -Parent $bak
          if (-not (Test-Path $bakDir)) {
            New-Item -ItemType Directory -Force -Path $bakDir | Out-Null
          }
          Copy-Item -LiteralPath $full -Destination $bak -Force
          Remove-Item -LiteralPath $full -Force -ErrorAction Stop
          $manifest.Add([pscustomobject]@{ Relative = $relNorm; Action = "will_delete" }) | Out-Null
          [void]$orphanRels.Add($relNorm)
        }
      }
    }
    if ($orphanRels.Count -gt 0) {
      Write-Info ("Удалено orphan-файлов (нет в новом zip): {0}" -f $orphanRels.Count)
    }

    # Ensure preserve dirs exist
    foreach ($d in @("models", "meetings", "logs", "runtime\browser", "runtime\ollama")) {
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
    } elseif ($item.Action -eq "will_delete") {
      # Удалённый при apply файл — восстановить из backup, если есть.
      if (Test-Path -LiteralPath $bak) {
        $destDir = Split-Path -Parent $dest
        if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Force -Path $destDir | Out-Null }
        Copy-Item -LiteralPath $bak -Destination $dest -Force
      }
    } elseif (Test-Path -LiteralPath $bak) {
      $destDir = Split-Path -Parent $dest
      if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Force -Path $destDir | Out-Null }
      Copy-Item -LiteralPath $bak -Destination $dest -Force
    }
  }
}

function Read-LogicManifest {
  param([string]$StagingRoot)
  $path = Join-Path $StagingRoot "logic-manifest.json"
  if (-not (Test-Path -LiteralPath $path)) {
    throw "В logic-zip нет logic-manifest.json"
  }
  $raw = Get-Content -LiteralPath $path -Raw -Encoding UTF8
  $doc = $raw | ConvertFrom-Json
  if ($null -eq $doc) { throw "logic-manifest.json пуст или некорректен" }
  return $doc
}

function Test-LogicManifestCompatible {
  <#
  .SYNOPSIS
    Проверка schema / base_version / fingerprint до записи в install.
    Возвращает hashtable @{ Ok = $bool; Reason = $string; Code = $int }
    Code 5 = incompat logic; 4 = прочая ошибка манифеста.
  #>
  param(
    $Manifest,
    [string]$InstallDir,
    [string]$InstalledVersion,
    [switch]$Force
  )
  if ($null -eq $Manifest) {
    return @{ Ok = $false; Reason = "манифест отсутствует"; Code = 4 }
  }
  $schema = 0
  if ($Manifest.PSObject.Properties.Name -contains "schema_version") {
    try { $schema = [int]$Manifest.schema_version } catch { $schema = -1 }
  }
  if ($schema -lt 1) {
    return @{ Ok = $false; Reason = "некорректный schema_version"; Code = 4 }
  }
  if ($schema -gt $script:LogicManifestSchemaMax) {
    return @{
      Ok = $false
      Reason = "schema_version $schema новее поддерживаемой $($script:LogicManifestSchemaMax)"
      Code = 5
    }
  }

  $targetVer = Normalize-VersionString ([string]$Manifest.version)
  $baseVer = Normalize-VersionString ([string]$Manifest.base_version)
  if (-not $targetVer -or -not $baseVer) {
    return @{ Ok = $false; Reason = "version/base_version в манифесте некорректны"; Code = 4 }
  }
  if ((Compare-SemVer -Left $baseVer -Right $targetVer) -ge 0) {
    return @{ Ok = $false; Reason = "base_version должна быть строго старше version"; Code = 4 }
  }

  if ([string]::IsNullOrWhiteSpace($InstalledVersion)) {
    return @{
      Ok = $false
      Reason = "неизвестна установленная версия — logic неприменим (нужен VERSION или full-установка)"
      Code = 5
    }
  }
  if ((Compare-SemVer -Left $InstalledVersion -Right $baseVer) -lt 0) {
    return @{
      Ok = $false
      Reason = "установленная $InstalledVersion < base_version $baseVer"
      Code = 5
    }
  }
  $cmpTarget = Compare-SemVer -Left $InstalledVersion -Right $targetVer
  if ($cmpTarget -gt 0 -and -not $Force) {
    return @{
      Ok = $false
      Reason = "установленная $InstalledVersion новее цели $targetVer (нужен -Force для понижения)"
      Code = 5
    }
  }
  if ($cmpTarget -eq 0 -and -not $Force) {
    return @{
      Ok = $false
      Reason = "уже установлена $targetVer (нужен -Force для переустановки logic)"
      Code = 5
    }
  }

  $algo = ""
  if ($Manifest.PSObject.Properties.Name -contains "runtime_fingerprint_algo") {
    $algo = [string]$Manifest.runtime_fingerprint_algo
  }
  if ($algo -ne "path-size-v1") {
    return @{ Ok = $false; Reason = "неизвестный runtime_fingerprint_algo: $algo"; Code = 5 }
  }
  $wantFp = [string]$Manifest.runtime_fingerprint
  if (-not (Get-Command Get-InstallRuntimeFingerprint -ErrorAction SilentlyContinue)) {
    return @{ Ok = $false; Reason = "нет функции fingerprint (runtime_fingerprint.ps1)"; Code = 4 }
  }
  $haveFp = Get-InstallRuntimeFingerprint -Root $InstallDir
  if ([string]::IsNullOrWhiteSpace($haveFp)) {
    return @{
      Ok = $false
      Reason = "не удалось вычислить runtime_fingerprint установки (нет runtime/python?) — нужен full"
      Code = 5
    }
  }
  if (-not (Test-RuntimeFingerprintsEqual -Left $haveFp -Right $wantFp)) {
    return @{
      Ok = $false
      Reason = ("runtime_fingerprint не совпал (установка и logic-пакет из разных линеек рантайма). " +
        "Нужен full-обновление (-Mode full). Установка=$haveFp манифест=$wantFp")
      Code = 5
    }
  }

  # post_install в schema 1 не выполняем; непустой — отказ (безопасный режим).
  if ($Manifest.PSObject.Properties.Name -contains "post_install") {
    $post = @($Manifest.post_install)
    if ($post.Count -gt 0) {
      return @{
        Ok = $false
        Reason = "schema 1 запрещает непустой post_install"
        Code = 5
      }
    }
  }

  return @{ Ok = $true; Reason = ""; Code = 0; TargetVersion = $targetVer }
}

function Invoke-LogicUpdate {
  param(
    [string]$InstallDir,
    [string]$StagingRoot,
    $Manifest,
    $Chain = $null,
    [switch]$KeepMarker
  )

  $files = @()
  if ($Manifest.PSObject.Properties.Name -contains "files") {
    $files = @($Manifest.files)
  }
  $deleted = @()
  if ($Manifest.PSObject.Properties.Name -contains "deleted") {
    $deleted = @($Manifest.deleted)
  }
  if ($files.Count -eq 0 -and $deleted.Count -eq 0) {
    throw "пустой logic-манифест (files и deleted пусты)"
  }

  # Validate paths + staging sha/size BEFORE any install writes.
  $stagingFiles = @{}
  $stagingExpectedSha = @{}
  $installFullPre = [System.IO.Path]::GetFullPath($InstallDir)
  $installPrefixPre = $installFullPre.Replace('/', '\').TrimEnd('\') + '\'
  foreach ($item in $files) {
    $rel = ConvertTo-LogicRelPath -Path ([string]$item.path)
    if (-not (Test-IsSafeLogicRelPath -Path $rel)) {
      throw "небезопасный path в манифесте: $($item.path)"
    }
    if (Test-IsLogicProtectedPath -RelativePath $rel) {
      throw "защищённый path в files[] запрещён: $rel"
    }
    $src = Join-Path $StagingRoot ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar)
    $srcFull = [System.IO.Path]::GetFullPath($src)
    $stageFull = [System.IO.Path]::GetFullPath($StagingRoot)
    $stagePrefix = $stageFull.Replace('/', '\').TrimEnd('\') + '\'
    $srcNorm = $srcFull.Replace('/', '\').TrimEnd('\')
    if ($srcNorm -ne $stageFull.Replace('/', '\').TrimEnd('\') -and
        -not $srcNorm.StartsWith($stagePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
      throw "path traversal в staging: $rel"
    }
    $destProbe = [System.IO.Path]::GetFullPath(
      (Join-Path $InstallDir ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar))
    )
    $destProbeNorm = $destProbe.Replace('/', '\').TrimEnd('\')
    if ($destProbeNorm -ne $installFullPre.Replace('/', '\').TrimEnd('\') -and
        -not $destProbeNorm.StartsWith($installPrefixPre, [System.StringComparison]::OrdinalIgnoreCase)) {
      throw "path traversal в destination (files): $rel"
    }
    if (-not (Test-Path -LiteralPath $srcFull -PathType Leaf)) {
      throw "в staging нет файла из манифеста: $rel"
    }
    $fi = Get-Item -LiteralPath $srcFull -Force
    if ($fi.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
      throw "symlink/reparse в staging запрещён: $rel"
    }
    $actualSize = [int64]$fi.Length
    $expectedSize = [int64]$item.size
    if ($actualSize -ne $expectedSize) {
      throw "size mismatch staging $rel : $actualSize ≠ $expectedSize"
    }
    $actualSha = Get-FileSha256Hex -Path $srcFull
    $expectedSha = ([string]$item.sha256).ToLowerInvariant()
    if ($actualSha -ne $expectedSha) {
      throw "sha256 mismatch staging $rel"
    }
    $stagingFiles[$rel] = $srcFull
    $stagingExpectedSha[$rel] = $expectedSha
  }
  foreach ($d in $deleted) {
    $rel = ConvertTo-LogicRelPath -Path ([string]$d)
    if (-not (Test-IsSafeLogicRelPath -Path $rel)) {
      throw "небезопасный path в deleted: $d"
    }
    if (Test-IsLogicProtectedPath -RelativePath $rel) {
      throw "защищённый path в deleted[] запрещён: $rel"
    }
    $destProbe = [System.IO.Path]::GetFullPath(
      (Join-Path $InstallDir ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar))
    )
    $destProbeNorm = $destProbe.Replace('/', '\').TrimEnd('\')
    if ($destProbeNorm -ne $installFullPre.Replace('/', '\').TrimEnd('\') -and
        -not $destProbeNorm.StartsWith($installPrefixPre, [System.StringComparison]::OrdinalIgnoreCase)) {
      throw "path traversal в destination (deleted): $rel"
    }
  }

  $targetVer = Normalize-VersionString ([string]$Manifest.version)
  $backupSuffix = [guid]::NewGuid().ToString("n").Substring(0, 8)
  $backupRoot = Join-Path $InstallDir (
    ".update-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + $backupSuffix
  )
  $manifestList = New-Object System.Collections.Generic.List[object]
  $applied = 0
  $total = $files.Count + $deleted.Count

  try {
    $chainForMarker = $null
    if ($null -ne $Chain) {
      $prevBackups = @()
      $fromVer = ""
      $stepsArr = @()
      $curIdx = 0
      $isDict = ($Chain -is [System.Collections.IDictionary])
      if ($isDict) {
        if ($Chain.Contains("step_backups")) { $prevBackups = @($Chain["step_backups"]) }
        if ($Chain.Contains("from_version")) { $fromVer = [string]$Chain["from_version"] }
        if ($Chain.Contains("steps")) { $stepsArr = @($Chain["steps"]) }
        if ($Chain.Contains("current_index")) { $curIdx = [int]$Chain["current_index"] }
      } else {
        if ($Chain.PSObject.Properties.Name -contains "step_backups") { $prevBackups = @($Chain.step_backups) }
        if ($Chain.PSObject.Properties.Name -contains "from_version") { $fromVer = [string]$Chain.from_version }
        if ($Chain.PSObject.Properties.Name -contains "steps") { $stepsArr = @($Chain.steps) }
        if ($Chain.PSObject.Properties.Name -contains "current_index") { $curIdx = [int]$Chain.current_index }
      }
      $withCurrent = New-Object System.Collections.Generic.List[string]
      foreach ($pb in $prevBackups) {
        if (-not [string]::IsNullOrWhiteSpace([string]$pb)) { [void]$withCurrent.Add([string]$pb) }
      }
      $already = $false
      foreach ($pb in @($withCurrent)) {
        if ($pb -eq $backupRoot) { $already = $true; break }
      }
      if (-not $already) { [void]$withCurrent.Add($backupRoot) }
      $chainForMarker = [ordered]@{
        from_version  = $fromVer
        steps         = @($stepsArr)
        current_index = $curIdx
        step_backups  = @($withCurrent)
      }
    }

    Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "backing_up" `
      -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied 0 `
      -Chain $chainForMarker | Out-Null
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    Write-Info "Резервная копия logic-файлов: $backupRoot"

    $touchPaths = New-Object System.Collections.Generic.List[string]
    foreach ($item in $files) {
      $rel = ConvertTo-LogicRelPath -Path ([string]$item.path)
      [void]$touchPaths.Add($rel)
    }
    foreach ($d in $deleted) {
      $rel = ConvertTo-LogicRelPath -Path ([string]$d)
      [void]$touchPaths.Add($rel)
    }

    foreach ($rel in @($touchPaths)) {
      $dest = Join-Path $InstallDir ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar)
      if (Test-Path -LiteralPath $dest -PathType Leaf) {
        $bak = Join-Path $backupRoot ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar)
        $bakDir = Split-Path -Parent $bak
        if (-not (Test-Path $bakDir)) {
          New-Item -ItemType Directory -Force -Path $bakDir | Out-Null
        }
        Copy-Item -LiteralPath $dest -Destination $bak -Force
        $action = "replaced"
        # если путь только в deleted — will_delete
        $inFiles = $false
        foreach ($item in $files) {
          if ((ConvertTo-LogicRelPath -Path ([string]$item.path)) -eq $rel) { $inFiles = $true; break }
        }
        if (-not $inFiles) { $action = "will_delete" }
        $manifestList.Add([pscustomobject]@{ Relative = $rel; Action = $action }) | Out-Null
      } else {
        $inFiles = $false
        foreach ($item in $files) {
          if ((ConvertTo-LogicRelPath -Path ([string]$item.path)) -eq $rel) { $inFiles = $true; break }
        }
        if ($inFiles) {
          $manifestList.Add([pscustomobject]@{ Relative = $rel; Action = "added" }) | Out-Null
        }
      }
    }

    $bakManifestPath = Join-Path $backupRoot "manifest.json"
    ($manifestList | ConvertTo-Json -Depth 4) | Set-Content -Path $bakManifestPath -Encoding UTF8

    Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "applying" `
      -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied 0 `
      -Chain $chainForMarker | Out-Null

    # Сначала удаления, потом записи.
    foreach ($d in $deleted) {
      $rel = ConvertTo-LogicRelPath -Path ([string]$d)
      if (Test-IsLogicProtectedPath -RelativePath $rel) {
        throw "защищённый path в deleted[] при apply: $rel"
      }
      $dest = Join-Path $InstallDir ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar)
      $destFull = [System.IO.Path]::GetFullPath($dest)
      $installFull = [System.IO.Path]::GetFullPath($InstallDir)
      $installPrefix = $installFull.Replace('/', '\').TrimEnd('\') + '\'
      $destNorm = $destFull.Replace('/', '\').TrimEnd('\')
      if ($destNorm -ne $installFull.Replace('/', '\').TrimEnd('\') -and
          -not $destNorm.StartsWith($installPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "path traversal при delete: $rel"
      }
      if (Test-Path -LiteralPath $destFull) {
        $destItem = Get-Item -LiteralPath $destFull -Force
        if ($destItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
          throw "symlink/reparse в destination при delete запрещён: $rel"
        }
        Remove-Item -LiteralPath $destFull -Force -ErrorAction Stop
      }
      $applied++
      Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "applying" `
        -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied $applied `
        -Chain $chainForMarker | Out-Null
    }

    foreach ($item in $files) {
      $rel = ConvertTo-LogicRelPath -Path ([string]$item.path)
      if (Test-IsLogicProtectedPath -RelativePath $rel) {
        throw "защищённый path в files[] при apply: $rel"
      }
      $srcFull = $stagingFiles[$rel]
      $dest = Join-Path $InstallDir ($rel -replace '/', [System.IO.Path]::DirectorySeparatorChar)
      $destFull = [System.IO.Path]::GetFullPath($dest)
      $installFull = [System.IO.Path]::GetFullPath($InstallDir)
      $installPrefix = $installFull.Replace('/', '\').TrimEnd('\') + '\'
      $destNorm = $destFull.Replace('/', '\').TrimEnd('\')
      if ($destNorm -ne $installFull.Replace('/', '\').TrimEnd('\') -and
          -not $destNorm.StartsWith($installPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "path traversal при apply: $rel"
      }
      # N3: destination не должен быть reparse/junction
      if (Test-Path -LiteralPath $destFull) {
        $destItem = Get-Item -LiteralPath $destFull -Force
        if ($destItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
          throw "symlink/reparse в destination при apply запрещён: $rel"
        }
      }
      # N6: повторный hash перед copy (TOCTOU staging)
      $rehash = Get-FileSha256Hex -Path $srcFull
      if ($rehash -ne $stagingExpectedSha[$rel]) {
        throw "TOCTOU: sha256 staging изменился перед copy: $rel"
      }
      $srcItem = Get-Item -LiteralPath $srcFull -Force
      if ($srcItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "symlink/reparse в staging перед copy запрещён: $rel"
      }
      $destDir = Split-Path -Parent $destFull
      if ($destDir -and -not (Test-Path -LiteralPath $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
      }
      Copy-Item -LiteralPath $srcFull -Destination $destFull -Force
      $applied++
      Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "applying" `
        -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied $applied `
        -Chain $chainForMarker | Out-Null
    }

    Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "finalizing" `
      -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied $applied `
      -Chain $chainForMarker | Out-Null

    # VERSION обязан быть в files[]; на всякий случай синхронизируем маркер.
    Set-Content -Path (Join-Path $InstallDir "VERSION") -Value $targetVer -Encoding ASCII -NoNewline

    # Q3: logic-manifest.json в install не копируем (только в zip).
    # Q4: backup оставляем пользователю (не удаляем).
    if ($KeepMarker) {
      Write-UpdateInProgressMarker -InstallDir $InstallDir -Phase "chain_step_done" `
        -TargetVersion $targetVer -BackupRoot $backupRoot -FilesTotal $total -FilesApplied $applied `
        -Chain $chainForMarker | Out-Null
    } else {
      Remove-UpdateInProgressMarker -InstallDir $InstallDir
    }
    Write-Info ("Logic-обновление применено файлов/удалений: {0}" -f $applied)
    return $backupRoot
  } catch {
    Write-WarnRu "Ошибка logic-установки, откат… $($_.Exception.Message)"
    try {
      Invoke-Rollback -InstallDir $InstallDir -BackupRoot $backupRoot
      if (-not $KeepMarker) {
        Remove-UpdateInProgressMarker -InstallDir $InstallDir
      }
    } catch {
      Write-WarnRu "Откат не удался полностью: $($_.Exception.Message). Маркер .update-in-progress.json сохранён."
    }
    throw
  }
}

function Invoke-DownloadAndVerifyAsset {
  param(
    $AssetRelease,
    [string]$WorkDir
  )
  $zipPath = Join-Path $WorkDir $AssetRelease.AssetName
  try {
    $script:LogicZipDownloadCount = [int]$script:LogicZipDownloadCount + 1
    Invoke-DownloadFile -Uri $AssetRelease.DownloadUrl -OutFile $zipPath `
      -ExpectedSize ([long]$AssetRelease.Size) -ApiAssetUrl $AssetRelease.ApiAssetUrl | Out-Null
  } catch {
    throw "download:$($_.Exception.Message)"
  }
  $actualSize = [long](Get-Item -LiteralPath $zipPath).Length
  if ($AssetRelease.Size -gt 0 -and $actualSize -ne [long]$AssetRelease.Size) {
    throw "size:$actualSize≠$($AssetRelease.Size)"
  }
  $expectedSha = $null
  try { $expectedSha = Resolve-ExpectedSha256 -ReleaseInfo $AssetRelease } catch { }
  if ($expectedSha) {
    $actualSha = Get-FileSha256Hex -Path $zipPath
    if ($actualSha -ne $expectedSha) {
      throw "sha256"
    }
  } else {
    # N1: hard-fail без checksum (logic всегда; full — только с -AllowInsecureNoChecksum)
    if ($AllowInsecureNoChecksum) {
      Write-WarnRu ("SHA256 для $($AssetRelease.AssetName) не найден — продолжаю ТОЛЬКО из-за " +
        "-AllowInsecureNoChecksum (небезопасно).")
    } else {
      throw "nochecksum"
    }
  }
  return $zipPath
}

function ConvertFrom-GenericList {
  <#
  .SYNOPSIS
    Копирует элементы IEnumerable/List в object[] (обход бага @() + Generic.List в pwsh).
  #>
  param($List)
  if ($null -eq $List) { return , @() }
  $tmp = New-Object System.Collections.Generic.List[object]
  foreach ($item in $List) { [void]$tmp.Add($item) }
  $arr = New-Object object[] $tmp.Count
  for ($i = 0; $i -lt $tmp.Count; $i++) { $arr[$i] = $tmp[$i] }
  return , $arr
}

function Read-LogicManifestFromZip {
  <#
  .SYNOPSIS
    Читает logic-manifest.json из zip без полной распаковки (локальный I/O).
  #>
  param([string]$ZipPath)
  if (-not (Test-Path -LiteralPath $ZipPath -PathType Leaf)) {
    throw "LogicZip не найден: $ZipPath"
  }
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $archive = $null
  try {
    $archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $ZipPath).Path)
    $entry = $null
    foreach ($e in $archive.Entries) {
      $name = $e.FullName.Replace('\', '/').TrimStart('/')
      if ($name -eq "logic-manifest.json") { $entry = $e; break }
    }
    if ($null -eq $entry) {
      throw "В logic-zip нет logic-manifest.json: $ZipPath"
    }
    $sr = New-Object System.IO.StreamReader($entry.Open())
    try {
      $raw = $sr.ReadToEnd()
    } finally {
      $sr.Dispose()
    }
    $doc = $raw | ConvertFrom-Json
    if ($null -eq $doc) { throw "logic-manifest.json пуст или некорректен: $ZipPath" }
    return $doc
  } finally {
    if ($null -ne $archive) { $archive.Dispose() }
  }
}

function Resolve-LocalLogicZipPaths {
  param([string[]]$LogicZipArgs)
  $result = New-Object System.Collections.Generic.List[string]
  foreach ($raw in @($LogicZipArgs)) {
    if ([string]::IsNullOrWhiteSpace($raw)) { continue }
    $parts = @($raw.Split(@(';'), [System.StringSplitOptions]::RemoveEmptyEntries))
    foreach ($part in $parts) {
      $p = $part.Trim()
      if ([string]::IsNullOrWhiteSpace($p)) { continue }
      if (-not (Test-Path -LiteralPath $p)) {
        throw "LogicZip не найден: $p"
      }
      $item = Get-Item -LiteralPath $p
      if ($item.PSIsContainer) {
        $found = @(Get-ChildItem -LiteralPath $item.FullName -Filter "*-win-x64-logic.zip" -File -ErrorAction SilentlyContinue)
        foreach ($f in $found) { [void]$result.Add($f.FullName) }
      } else {
        [void]$result.Add($item.FullName)
      }
    }
  }
  return @($result)
}

function New-LogicChainCatalogEntry {
  param(
    [string]$Version,
    [string]$BaseVersion = "",
    [long]$Size = 0,
    [string]$ZipPath = "",
    $Asset = $null,
    $ReleaseInfo = $null,
    $Manifest = $null
  )
  return [pscustomobject]@{
    Version     = $Version
    BaseVersion = $BaseVersion
    Size        = $Size
    ZipPath     = $ZipPath
    Asset       = $Asset
    ReleaseInfo = $ReleaseInfo
    Manifest    = $Manifest
  }
}

function Build-LogicChainPlanFromCatalog {
  <#
  .SYNOPSIS
    План цепочки по каталогу (манифесты и/или релизы) ДО загрузки zip.
    Возвращает @{ Ok; Reason; Code; Steps; TotalSize; SuggestFull }
    Steps — массив catalog entries от первого шага к цели.
  #>
  param(
    [string]$InstalledVersion,
    [string]$TargetVersion,
    $Catalog,
    [int]$MaxSteps = 3,
    [string[]]$AllReleaseVersions = @()
  )
  $installed = Normalize-VersionString $InstalledVersion
  $target = Normalize-VersionString $TargetVersion
  if (-not $installed -or -not $target) {
    return @{ Ok = $false; Reason = "версии installed/target некорректны"; Code = 5; Steps = @(); TotalSize = 0L; SuggestFull = $true }
  }
  if ((Compare-SemVer -Left $installed -Right $target) -ge 0) {
    return @{ Ok = $false; Reason = "цель $target не новее установленной $installed"; Code = 5; Steps = @(); TotalSize = 0L; SuggestFull = $false }
  }

  # Не использовать @() на Generic.List[object] (Argument types do not match в pwsh).
  $entries = New-Object System.Collections.Generic.List[object]
  if ($null -ne $Catalog) {
    foreach ($ce in $Catalog) { [void]$entries.Add($ce) }
  }
  $hasAnyBase = $false
  foreach ($e in $entries) {
    if (-not [string]::IsNullOrWhiteSpace([string]$e.BaseVersion)) { $hasAnyBase = $true; break }
  }

  if ($hasAnyBase) {
    # Граф base_version -> version (офлайн / известные манифесты).
    $byVersion = @{}
    foreach ($e in $entries) {
      $v = Normalize-VersionString ([string]$e.Version)
      if (-not $v) { continue }
      $byVersion[$v] = $e
    }
    if (-not $byVersion.ContainsKey($target)) {
      return @{
        Ok = $false
        Reason = ("Нет logic-пакета для цели $target в переданных zip/каталоге. " +
          "Full быстрее и надежнее: -Mode full -Version $target")
        Code = 5
        Steps = @()
        TotalSize = 0L
        SuggestFull = $true
      }
    }
    $pathRev = New-Object System.Collections.Generic.List[object]
    $cursor = $target
    $guard = 0
    while ($guard -lt 32) {
      $guard++
      if (-not $byVersion.ContainsKey($cursor)) {
        return @{
          Ok = $false
          Reason = ("Цепочка до $target разорвана: нет пакета $cursor. " +
            "Full быстрее и надежнее: -Mode full -Version $target")
          Code = 5
          Steps = @()
          TotalSize = 0L
          SuggestFull = $true
        }
      }
      $node = $byVersion[$cursor]
      [void]$pathRev.Add($node)
      $base = Normalize-VersionString ([string]$node.BaseVersion)
      if (-not $base) {
        return @{ Ok = $false; Reason = "у пакета $cursor пустой base_version"; Code = 4; Steps = @(); TotalSize = 0L; SuggestFull = $true }
      }
      if ((Compare-SemVer -Left $installed -Right $base) -ge 0) {
        break
      }
      $cursor = $base
    }
    if ($guard -ge 32) {
      return @{ Ok = $false; Reason = "цикл в цепочке base_version"; Code = 4; Steps = @(); TotalSize = 0L; SuggestFull = $true }
    }
    $steps = New-Object System.Collections.Generic.List[object]
    $i = $pathRev.Count - 1
    while ($i -ge 0) {
      [void]$steps.Add($pathRev[$i])
      $i--
    }
    if ($steps.Count -gt $MaxSteps) {
      return @{
        Ok = $false
        Reason = ("Цепочка $installed -> $target требует $($steps.Count) шагов (лимит $MaxSteps, limit=$MaxSteps). " +
          "Full быстрее и надежнее: -Mode full -Version $target")
        Code = 5
        Steps = @()
        TotalSize = 0L
        SuggestFull = $true
      }
    }
    $total = [int64]0
    $stepArr = New-Object object[] $steps.Count
    for ($si = 0; $si -lt $steps.Count; $si++) {
      $stepArr[$si] = $steps[$si]
      $total = $total + [int64]$steps[$si].Size
    }
    return @{ Ok = $true; Reason = ""; Code = 0; Steps = $stepArr; TotalSize = $total; SuggestFull = $false }
  }

  # Онлайн без манифестов: logic-активы + дырки по списку релизов.
  $logicSorted = New-Object System.Collections.Generic.List[object]
  foreach ($e in $entries) {
    $v = Normalize-VersionString ([string]$e.Version)
    if (-not $v) { continue }
    if ((Compare-SemVer -Left $installed -Right $v) -lt 0 -and (Compare-SemVer -Left $v -Right $target) -le 0) {
      [void]$logicSorted.Add($e)
    }
  }
  $arr = New-Object object[] $logicSorted.Count
  for ($li = 0; $li -lt $logicSorted.Count; $li++) { $arr[$li] = $logicSorted[$li] }
  # Сортировка через пузырёк Compare-SemVer (не строковый Sort-Object).
  for ($a = 0; $a -lt $arr.Count; $a++) {
    for ($b = $a + 1; $b -lt $arr.Count; $b++) {
      $va = Normalize-VersionString ([string]$arr[$a].Version)
      $vb = Normalize-VersionString ([string]$arr[$b].Version)
      if ((Compare-SemVer -Left $va -Right $vb) -gt 0) {
        $tmp = $arr[$a]
        $arr[$a] = $arr[$b]
        $arr[$b] = $tmp
      }
    }
  }
  if ($arr.Count -eq 0) {
    return @{
      Ok = $false
      Reason = ("Нет logic-активов между $installed и $target. " +
        "Full быстрее и надежнее: -Mode full -Version $target")
      Code = 5
      Steps = @()
      TotalSize = 0L
      SuggestFull = $true
    }
  }
  $lastVer = Normalize-VersionString ([string]$arr[$arr.Count - 1].Version)
  if ($lastVer -ne $target) {
    return @{
      Ok = $false
      Reason = ("Нет logic-актива цели $target (последний кандидат $lastVer). " +
        "Full быстрее и надежнее: -Mode full -Version $target")
      Code = 5
      Steps = @()
      TotalSize = 0L
      SuggestFull = $true
    }
  }
  $logicSet = @{}
  foreach ($e in $arr) {
    $logicSet[(Normalize-VersionString ([string]$e.Version))] = $true
  }
  foreach ($rvRaw in @($AllReleaseVersions)) {
    $rv = Normalize-VersionString $rvRaw
    if (-not $rv) { continue }
    if ((Compare-SemVer -Left $installed -Right $rv) -ge 0) { continue }
    if ((Compare-SemVer -Left $rv -Right $target) -ge 0) { continue }
    if (-not $logicSet.ContainsKey($rv)) {
      return @{
        Ok = $false
        Reason = ("Промежуточный релиз $rv без logic-актива; цепочка $installed -> $target недостижима. " +
          "Full быстрее и надежнее: -Mode full -Version $target")
        Code = 5
        Steps = @()
        TotalSize = 0L
        SuggestFull = $true
      }
    }
  }
  if ($arr.Count -gt $MaxSteps) {
    return @{
      Ok = $false
      Reason = ("Цепочка $installed -> $target требует $($arr.Count) шагов (лимит $MaxSteps, limit=$MaxSteps). " +
        "Full быстрее и надежнее: -Mode full -Version $target")
      Code = 5
      Steps = @()
      TotalSize = 0L
      SuggestFull = $true
    }
  }
  $total2 = 0L
  foreach ($s in $arr) { $total2 += [long]$s.Size }
  return @{ Ok = $true; Reason = ""; Code = 0; Steps = @($arr); TotalSize = $total2; SuggestFull = $false }
}

function Get-LogicReleaseCatalog {
  <#
  .SYNOPSIS
    Каталог logic-активов и список версий релизов из GitHub API (без скачивания zip).
  #>
  param([switch]$AllowPrerelease)
  $base = "https://api.github.com/repos/$($script:RepoOwner)/$($script:RepoName)"
  $catalog = New-Object System.Collections.Generic.List[object]
  $allVers = New-Object System.Collections.Generic.List[string]
  $page = 1
  while ($page -le 5) {
    $list = Invoke-GitHubJson -Uri "$base/releases?per_page=30&page=$page"
    if (-not $list -or @($list).Count -eq 0) { break }
    foreach ($rel in @($list)) {
      if ($rel.draft) { continue }
      if ($rel.prerelease -and -not $AllowPrerelease) { continue }
      $norm = Normalize-VersionString $rel.tag_name
      $logicAsset = Find-LogicZipAsset -Assets $rel.assets
      if (-not $norm -and $null -ne $logicAsset -and ($logicAsset.name -match $script:LogicAssetRegex)) {
        $norm = $Matches['ver']
      }
      if ($norm) { [void]$allVers.Add($norm) }
      if ($null -eq $logicAsset) { continue }
      if (-not $norm) { continue }
      $relInfo = @{
        Tag         = $rel.tag_name
        Version     = $norm
        Prerelease  = [bool]$rel.prerelease
        Assets      = @($rel.assets)
        ReleaseBody = [string]$rel.body
      }
      $assetInfo = New-AssetReleaseInfo -ReleaseInfo $relInfo -Asset $logicAsset
      [void]$catalog.Add((New-LogicChainCatalogEntry -Version $norm -Size ([long]$logicAsset.size) `
          -Asset $logicAsset -ReleaseInfo $assetInfo))
    }
    $page++
  }
  return @{
    Catalog            = (ConvertFrom-GenericList -List $catalog)
    AllReleaseVersions = (ConvertFrom-GenericList -List $allVers)
  }
}

function Write-LogicChainPlan {
  param(
    [string]$InstalledVersion,
    $Plan
  )
  $steps = @($Plan.Steps)
  $mb = ([double]$Plan.TotalSize) / 1MB
  Write-Host ("Цепочка logic: {0} шаг(ов), суммарно ~{1:N1} МБ" -f $steps.Count, $mb)
  $idx = 1
  $prev = $InstalledVersion
  foreach ($s in $steps) {
    $ver = Normalize-VersionString ([string]$s.Version)
    Write-Host ("  {0}/{1}: {2} -> {3}" -f $idx, $steps.Count, $prev, $ver)
    $prev = $ver
    $idx++
  }
}

function Invoke-LogicChainFromSteps {
  <#
  .SYNOPSIS
    Применяет план цепочки: gate на каждом шаге; при сбое — откат к origin.
  #>
  param(
    [string]$InstallDir,
    [string]$InstalledVersion,
    $Plan,
    [string]$WorkDir,
    [switch]$Force
  )
  $steps = @($Plan.Steps)
  $stepVersions = @()
  foreach ($s in $steps) { $stepVersions += ,(Normalize-VersionString ([string]$s.Version)) }
  $finalTarget = $stepVersions[$stepVersions.Count - 1]
  $stepBackups = New-Object System.Collections.Generic.List[string]
  $currentInstalled = $InstalledVersion

  Write-LogicChainPlan -InstalledVersion $InstalledVersion -Plan $Plan

  try {
    for ($i = 0; $i -lt $steps.Count; $i++) {
      $step = $steps[$i]
      $stepVer = Normalize-VersionString ([string]$step.Version)
      Write-Step ("Цепочка logic: шаг {0}/{1} -> {2}" -f ($i + 1), $steps.Count, $stepVer)

      $zipPath = [string]$step.ZipPath
      if ([string]::IsNullOrWhiteSpace($zipPath)) {
        if ($null -eq $step.ReleaseInfo) {
          throw "у шага $stepVer нет ZipPath и ReleaseInfo"
        }
        $zipPath = Invoke-DownloadAndVerifyAsset -AssetRelease $step.ReleaseInfo -WorkDir $WorkDir
      }

      $extractDir = Join-Path $WorkDir ("extract-chain-" + $stepVer)
      if (Test-Path -LiteralPath $extractDir) {
        Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue
      }
      New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
      Expand-SafeArchive -ZipPath $zipPath -Destination $extractDir
      $staging = Get-StagingRootContent -ExtractDir $extractDir
      $manifest = Read-LogicManifest -StagingRoot $staging

      Write-Step "Проверка совместимости logic (fingerprint / base_version)"
      $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $InstallDir `
        -InstalledVersion $currentInstalled -Force:$Force
      if (-not $gate.Ok) {
        throw ("gate шаг ${stepVer}: $($gate.Reason)")
      }
      Write-Info "Logic совместим (fingerprint OK, base_version OK)"

      $chainState = @{
        from_version  = $InstalledVersion
        steps         = @($stepVersions)
        current_index = $i
        step_backups  = (ConvertFrom-GenericList -List $stepBackups)
      }
      $isLast = ($i -eq ($steps.Count - 1))
      $backup = Invoke-LogicUpdate -InstallDir $InstallDir -StagingRoot $staging -Manifest $manifest `
        -Chain $chainState -KeepMarker:(-not $isLast)
      [void]$stepBackups.Add($backup)
      $currentInstalled = $stepVer
      Write-Info ("Шаг цепочки завершён: VERSION={0}" -f $currentInstalled)
    }
    Remove-UpdateInProgressMarker -InstallDir $InstallDir
    return @{ TargetVersion = $finalTarget; StepBackups = (ConvertFrom-GenericList -List $stepBackups) }
  } catch {
    Write-WarnRu ("Ошибка цепочки logic: $($_.Exception.Message). Откат к {0}…" -f $InstalledVersion)
    try {
      Invoke-LogicChainRollback -InstallDir $InstallDir -StepBackups (ConvertFrom-GenericList -List $stepBackups)
      Remove-UpdateInProgressMarker -InstallDir $InstallDir
    } catch {
      Write-WarnRu "Откат цепочки не удался полностью: $($_.Exception.Message). Маркер сохранён."
    }
    throw
  }
}

# --- Main ------------------------------------------------------------------

function Main {
  Write-Step "jazz-scribe: обновление portable-сборки (Windows)"

  # -Mode logic-chain ≡ logic + AllowChain
  if ($Mode -eq "logic-chain") {
    $Mode = "logic"
    $AllowChain = $true
  }
  Write-Info "Режим канала: $Mode$(if ($AllowChain) { ' (AllowChain)' } else { '' })"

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

  # Восстановление после обрыва (до выбора канала).
  Repair-IncompleteUpdate -InstallDir $install

  if ($installed) {
    Write-Info "Установленная версия: $installed"
  } elseif ($hasInstall) {
    Write-Info "Установленная версия: неизвестна (нет VERSION / не удалось прочитать пакет)"
  } else {
    Write-Info "Установка ещё не найдена — будет создан новый каталог."
  }

  if ($Mode -eq "logic" -and -not $hasInstall) {
    Exit-WithCode -Code 5 -Message " -Mode logic требует существующую portable-установку. Для первой установки используйте -Mode full."
  }

  # Локальный logic-zip (офлайн / QA): без GitHub.
  $logicZipArgs = @($LogicZip | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
  if ($logicZipArgs.Count -gt 0) {
    if ($Mode -ne "logic") {
      Exit-WithCode -Code 1 -Message "-LogicZip допустим только вместе с -Mode logic (или logic-chain)."
    }
    try {
      $localPaths = @(Resolve-LocalLogicZipPaths -LogicZipArgs $logicZipArgs)
    } catch {
      Exit-WithCode -Code 1 -Message $_.Exception.Message
    }
    if ($localPaths.Count -eq 0) {
      Exit-WithCode -Code 1 -Message "LogicZip: не найдено ни одного *-win-x64-logic.zip"
    }
    Write-Info ("Локальный logic-zip: {0} файл(ов) (GitHub пропущен)" -f $localPaths.Count)
    foreach ($lp in $localPaths) { Write-Info "  - $lp" }

    $catalog = New-Object System.Collections.Generic.List[object]
    foreach ($lp in $localPaths) {
      try {
        $man = Read-LogicManifestFromZip -ZipPath $lp
      } catch {
        Exit-WithCode -Code 4 -Message $_.Exception.Message
      }
      $ver = Normalize-VersionString ([string]$man.version)
      $base = Normalize-VersionString ([string]$man.base_version)
      $sz = [long](Get-Item -LiteralPath $lp).Length
      [void]$catalog.Add((New-LogicChainCatalogEntry -Version $ver -BaseVersion $base -Size $sz `
          -ZipPath $lp -Manifest $man))
    }

    $wantTarget = Normalize-VersionString $Version
    if (-not $wantTarget) {
      $wantTarget = Normalize-VersionString ([string]$catalog[0].Version)
      foreach ($c in $catalog) {
        $cv = Normalize-VersionString ([string]$c.Version)
        if ((Compare-SemVer -Left $wantTarget -Right $cv) -lt 0) { $wantTarget = $cv }
      }
    }

    $needChain = $AllowChain -or ($localPaths.Count -gt 1)
    if ($needChain) {
      $script:LogicZipDownloadCount = 0
      $plan = Build-LogicChainPlanFromCatalog -InstalledVersion $installed -TargetVersion $wantTarget `
        -Catalog $catalog -MaxSteps $script:MaxLogicChainSteps
      if (-not $plan.Ok) {
        Exit-WithCode -Code $plan.Code -Message $plan.Reason
      }
      if ($DryRun) {
        Write-Host "[DryRun] Канал: logic-chain (локальные zip)"
        Write-LogicChainPlan -InstalledVersion $installed -Plan $plan
        Write-Host "[DryRun] Загрузка пропущена; был бы apply цепочки без сети"
        Exit-WithCode -Code 0
      }
      $work = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-logic-chain-" + [guid]::NewGuid().ToString("n"))
      New-Item -ItemType Directory -Force -Path $work | Out-Null
      try {
        try {
          $result = Invoke-LogicChainFromSteps -InstallDir $install -InstalledVersion $installed `
            -Plan $plan -WorkDir $work -Force:$Force
        } catch {
          Exit-WithCode -Code 4 -Message "Logic-цепочка не удалась: $($_.Exception.Message)"
        }
        Write-Host ""
        Write-Host ("Готово (канал logic-chain, локальные zip). Установлена версия {0} -> {1}" -f $result.TargetVersion, $install)
        Write-Host "Проверка: jazz-scribe.cmd --version   и   jazz-scribe.cmd --self-check"
        Exit-WithCode -Code 0
      } finally {
        if ((-not $KeepZip) -and (Test-Path $work)) {
          try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } catch { }
        }
      }
    }

    # Один локальный zip без цепочки — прежнее поведение.
    $localLogicZip = $localPaths[0]
    if ($DryRun) {
      Write-Host "[DryRun] Канал: logic (локальный zip)"
      Write-Host "[DryRun] Загрузка пропущена; был бы apply из $localLogicZip"
      Exit-WithCode -Code 0
    }
    $work = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-logic-local-" + [guid]::NewGuid().ToString("n"))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
      $extractDir = Join-Path $work "extract-logic"
      New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
      try {
        Expand-SafeArchive -ZipPath $localLogicZip -Destination $extractDir
      } catch {
        Exit-WithCode -Code 4 -Message "Не удалось распаковать LogicZip: $($_.Exception.Message)"
      }
      $staging = Get-StagingRootContent -ExtractDir $extractDir
      try {
        $manifest = Read-LogicManifest -StagingRoot $staging
      } catch {
        Exit-WithCode -Code 4 -Message $_.Exception.Message
      }
      Write-Step "Проверка совместимости logic (fingerprint / base_version)"
      $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $install `
        -InstalledVersion $installed -Force:$Force
      if (-not $gate.Ok) {
        if ($AllowChain -and ($gate.Reason -match "base_version")) {
          Exit-WithCode -Code $gate.Code -Message (
            $gate.Reason + " Укажите промежуточные -LogicZip или каталог с ними для -AllowChain."
          )
        }
        Exit-WithCode -Code $gate.Code -Message $gate.Reason
      }
      Write-Info "Logic совместим (fingerprint OK, base_version OK)"
      Write-Step "Атомарное применение logic-обновления"
      try {
        $backup = Invoke-LogicUpdate -InstallDir $install -StagingRoot $staging -Manifest $manifest
        Write-Info "Резервная копия сохранена в: $backup"
      } catch {
        Exit-WithCode -Code 4 -Message "Logic-установка не удалась: $($_.Exception.Message)"
      }
      if ($KeepZip) {
        $kept = Join-Path $install ([System.IO.Path]::GetFileName($localLogicZip))
        Copy-Item -LiteralPath $localLogicZip -Destination $kept -Force
        Write-Info "Zip сохранён: $kept"
      }
      Write-Host ""
      Write-Host ("Готово (канал logic, локальный zip). Установлена версия {0} -> {1}" -f $gate.TargetVersion, $install)
      Write-Host "Проверка: jazz-scribe.cmd --version   и   jazz-scribe.cmd --self-check"
      Exit-WithCode -Code 0
    } finally {
      if ((-not $KeepZip) -and (Test-Path $work)) {
        try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } catch { }
      }
    }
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

  $logicAsset = Find-LogicZipAsset -Assets $release.Assets
  $fullAssetInfo = $release
  $logicAssetInfo = $null
  if ($null -ne $logicAsset) {
    $logicAssetInfo = New-AssetReleaseInfo -ReleaseInfo $release -Asset $logicAsset
  }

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

  # Выбор канала
  $channelPick = Resolve-UpdateChannel -Mode $Mode `
    -LogicAssetPresent ($null -ne $logicAssetInfo) `
    -HasInstall ([bool]$hasInstall) `
    -InstalledVersion $(if ($installed) { $installed } else { "" })
  if ($channelPick.Channel -eq "none") {
    Exit-WithCode -Code 5 -Message "В релизе $($release.Tag) нет актива *-win-x64-logic.zip"
  }
  $channel = $channelPick.Channel
  if ($Mode -eq "auto" -and $channel -eq "full" -and $channelPick.Reason) {
    Write-Info $channelPick.Reason
  }

  Write-Host ""
  Write-Host ("План: {0} -> {1}" -f ($(if ($installed) { $installed } else { "(нет)" }), $release.Version))
  Write-Host "Сохраняются: models/, meetings/, logs/, runtime/browser, .env и локальные конфиги."

  # Онлайн-цепочка: план по метаданным API до скачивания zip.
  if ($Mode -eq "logic" -and $AllowChain -and $installed) {
    Write-Step "Построение плана logic-цепочки (метаданные релизов, без загрузки zip)"
    $script:LogicZipDownloadCount = 0
    try {
      $catPack = Get-LogicReleaseCatalog -AllowPrerelease:$Prerelease
    } catch {
      Exit-WithCode -Code 2 -Message "Не удалось получить список релизов для цепочки: $($_.Exception.Message)"
    }
    $planOnline = Build-LogicChainPlanFromCatalog -InstalledVersion $installed `
      -TargetVersion $release.Version -Catalog $catPack.Catalog `
      -MaxSteps $script:MaxLogicChainSteps -AllReleaseVersions $catPack.AllReleaseVersions
    if (-not $planOnline.Ok) {
      if ($script:LogicZipDownloadCount -ne 0) {
        Write-WarnRu "Внутренняя ошибка: были загрузки при отказе плана ($($script:LogicZipDownloadCount))"
      }
      Exit-WithCode -Code $planOnline.Code -Message $planOnline.Reason
    }
    if ($DryRun) {
      Write-Host "[DryRun] Канал: logic-chain (GitHub metadata)"
      Write-LogicChainPlan -InstalledVersion $installed -Plan $planOnline
      Write-Host "[DryRun] Zip не скачивались (LogicZipDownloadCount=$($script:LogicZipDownloadCount))"
      Exit-WithCode -Code 0
    }
    $work = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-update-chain-" + [guid]::NewGuid().ToString("n"))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
      try {
        $result = Invoke-LogicChainFromSteps -InstallDir $install -InstalledVersion $installed `
          -Plan $planOnline -WorkDir $work -Force:$Force
      } catch {
        Exit-WithCode -Code 4 -Message "Logic-цепочка не удалась: $($_.Exception.Message)"
      }
      Write-Host ""
      Write-Host ("Готово (канал logic-chain). Установлена версия {0} -> {1}" -f $result.TargetVersion, $install)
      Write-Host "Проверка: jazz-scribe.cmd --version   и   jazz-scribe.cmd --self-check"
      Write-Host "Перед лайвом: jazz-scribe.cmd preflight  (памятка: docs\live-operator-runbook-ru.md)"
      Exit-WithCode -Code 0
    } finally {
      if (Test-Path $work) {
        try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } catch { }
      }
    }
  }

  if ($DryRun) {
    Write-Host ""
    if ($channel -eq "logic" -or $channel -eq "logic-candidate") {
      Write-Host "[DryRun] Кандидат канала: logic ($($logicAssetInfo.AssetName))"
      Write-Host "[DryRun] Для честной проверки совместимости скачаю logic-zip (несколько МБ)…"
      if ($DryRun -and $channel -eq "logic-candidate") {
        # скачиваем logic для плана
      }
      $dryWork = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-dry-" + [guid]::NewGuid().ToString("n"))
      New-Item -ItemType Directory -Force -Path $dryWork | Out-Null
      try {
        try {
          $logicZip = Invoke-DownloadAndVerifyAsset -AssetRelease $logicAssetInfo -WorkDir $dryWork
        } catch {
          $msg = $_.Exception.Message
          if ($msg -eq "sha256" -or $msg -eq "nochecksum" -or $msg.StartsWith("size:")) {
            Exit-WithCode -Code 3 -Message "DryRun: проверка logic-zip не прошла ($msg)"
          }
          Exit-WithCode -Code 2 -Message "DryRun: не удалось скачать logic-zip: $msg"
        }
        $extractDir = Join-Path $dryWork "extract"
        New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
        Expand-SafeArchive -ZipPath $logicZip -Destination $extractDir
        $staging = Get-StagingRootContent -ExtractDir $extractDir
        $manifest = Read-LogicManifest -StagingRoot $staging
        $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $install `
          -InstalledVersion $installed -Force:$Force
        if ($gate.Ok) {
          Write-Host "[DryRun] Logic совместим — был бы выбран канал logic."
        } else {
          Write-Host "[DryRun] Logic НЕ совместим: $($gate.Reason)"
          if ($Mode -eq "logic") {
            Write-Host "[DryRun] -Mode logic завершился бы с кодом $($gate.Code)"
          } else {
            Write-Host "[DryRun] auto перешёл бы на full: $($fullAssetInfo.DownloadUrl)"
          }
        }
      } finally {
        if (Test-Path $dryWork) {
          try { Remove-Item -LiteralPath $dryWork -Recurse -Force -ErrorAction SilentlyContinue } catch { }
        }
      }
      Exit-WithCode -Code 0
    }
    Write-Host "[DryRun] Канал: full"
    Write-Host "[DryRun] Загрузка и установка пропущены."
    Write-Host ("[DryRun] URL: {0}" -f $fullAssetInfo.DownloadUrl)
    Exit-WithCode -Code 0
  }

  $work = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-update-" + [guid]::NewGuid().ToString("n"))
  New-Item -ItemType Directory -Force -Path $work | Out-Null

  try {
    # --- Logic path ---
    if ($channel -eq "logic" -or $channel -eq "logic-candidate") {
      Write-Step "Канал logic: загрузка $($logicAssetInfo.AssetName)"
      Write-Info ("Размер logic: {0:N1} МБ" -f ($logicAssetInfo.Size / 1MB))
      try {
        $logicZip = Invoke-DownloadAndVerifyAsset -AssetRelease $logicAssetInfo -WorkDir $work
      } catch {
        $msg = $_.Exception.Message
        if ($msg -eq "sha256" -or $msg -eq "nochecksum" -or $msg.StartsWith("size:")) {
          Exit-WithCode -Code 3 -Message "Проверка logic-zip не прошла ($msg). Нужен SHA256 digest/checksum."
        }
        if ($Mode -eq "logic") {
          Exit-WithCode -Code 2 -Message "Загрузка logic-zip не удалась: $msg"
        }
        Write-WarnRu "Logic скачать не удалось ($msg) — перехожу на full"
        $channel = "full"
      }

      if ($channel -ne "full") {
        $extractDir = Join-Path $work "extract-logic"
        New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
        try {
          Expand-SafeArchive -ZipPath $logicZip -Destination $extractDir
        } catch {
          if ($Mode -eq "logic") {
            Exit-WithCode -Code 4 -Message "Не удалось распаковать logic-zip: $($_.Exception.Message)"
          }
          Write-WarnRu "Распаковка logic не удалась — перехожу на full"
          $channel = "full"
        }
      }

      if ($channel -ne "full") {
        $staging = Get-StagingRootContent -ExtractDir $extractDir
        try {
          $manifest = Read-LogicManifest -StagingRoot $staging
        } catch {
          if ($Mode -eq "logic") {
            Exit-WithCode -Code 4 -Message $_.Exception.Message
          }
          Write-WarnRu "$($_.Exception.Message) — перехожу на full"
          $channel = "full"
        }
      }

      if ($channel -ne "full") {
        Write-Step "Проверка совместимости logic (fingerprint / base_version)"
        $gate = Test-LogicManifestCompatible -Manifest $manifest -InstallDir $install `
          -InstalledVersion $installed -Force:$Force
        if (-not $gate.Ok) {
          if ($Mode -eq "logic") {
            Exit-WithCode -Code $gate.Code -Message $gate.Reason
          }
          Write-WarnRu "Logic несовместим: $($gate.Reason) — перехожу на full"
          $channel = "full"
        } else {
          Write-Info "Logic совместим (fingerprint OK, base_version OK)"
          Write-Step "Атомарное применение logic-обновления"
          try {
            $backup = Invoke-LogicUpdate -InstallDir $install -StagingRoot $staging -Manifest $manifest
            Write-Info "Резервная копия сохранена в: $backup"
          } catch {
            Exit-WithCode -Code 4 -Message "Logic-установка не удалась: $($_.Exception.Message)"
          }
          if ($KeepZip) {
            $kept = Join-Path $install $logicAssetInfo.AssetName
            Copy-Item -LiteralPath $logicZip -Destination $kept -Force
            Write-Info "Zip сохранён: $kept"
          }
          Write-Host ""
          Write-Host "Готово (канал logic). Установлена версия $($gate.TargetVersion) → $install"
          Write-Host "Проверка: jazz-scribe.cmd --version   и   jazz-scribe.cmd --self-check"
          Write-Host "Перед лайвом: jazz-scribe.cmd preflight  (памятка: docs\live-operator-runbook-ru.md)"
          Exit-WithCode -Code 0
        }
      }
    }

    # --- Full path (существующее поведение) ---
    Write-Step "Канал full: загрузка $($fullAssetInfo.AssetName)"
    Write-Info ("Размер full: {0:N1} МБ" -f ($fullAssetInfo.Size / 1MB))
    $zipPath = Join-Path $work $fullAssetInfo.AssetName
    $extractDir = Join-Path $work "extract-full"

    try {
      Invoke-DownloadFile -Uri $fullAssetInfo.DownloadUrl -OutFile $zipPath `
        -ExpectedSize ([long]$fullAssetInfo.Size) -ApiAssetUrl $fullAssetInfo.ApiAssetUrl | Out-Null
    } catch {
      Exit-WithCode -Code 2 -Message (
        "Загрузка zip не удалась: $($_.Exception.Message). " +
        "Повторите позже или скачайте jazz-scribe-*-win-x64.zip вручную из Releases."
      )
    }

    Write-Step "Проверка целостности"
    $actualSize = [long](Get-Item -LiteralPath $zipPath).Length
    if ($fullAssetInfo.Size -gt 0 -and $actualSize -ne [long]$fullAssetInfo.Size) {
      Exit-WithCode -Code 3 -Message (
        "Размер файла не совпал: $actualSize ≠ $($fullAssetInfo.Size). " +
        "Удалите битый zip и повторите; проверьте прокси/антивирус."
      )
    }
    Write-Info ("Размер OK: {0:N0} байт" -f $actualSize)

    $expectedSha = $null
    try {
      $expectedSha = Resolve-ExpectedSha256 -ReleaseInfo $fullAssetInfo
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
      # N1: без checksum — отказ, кроме явного -AllowInsecureNoChecksum
      if ($AllowInsecureNoChecksum) {
        Write-WarnRu ("SHA256 для актива не найден — продолжаю ТОЛЬКО из-за " +
          "-AllowInsecureNoChecksum (небезопасно).")
      } else {
        Exit-WithCode -Code 3 -Message (
          "SHA256 для актива не найден (нет digest и checksum-файла). " +
          "Отказ в целях безопасности. Повторите когда Release публикует .sha256/SHA256SUMS, " +
          "или (на свой риск) -AllowInsecureNoChecksum."
        )
      }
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
      $backup = Invoke-SafeUpdate -InstallDir $install -StagingRoot $staging -NewVersion $fullAssetInfo.Version
      Write-Info "Резервная копия сохранена в: $backup"
    } catch {
      Exit-WithCode -Code 4 -Message "Установка не удалась: $($_.Exception.Message)"
    }

    if ($KeepZip) {
      $kept = Join-Path $install $fullAssetInfo.AssetName
      Copy-Item -LiteralPath $zipPath -Destination $kept -Force
      Write-Info "Zip сохранён: $kept"
    }

    Write-Host ""
    Write-Host "Готово (канал full). Установлена версия $($fullAssetInfo.Version) → $install"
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
