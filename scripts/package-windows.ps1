# Build portable jazz-scribe-<ver>-win-x64 layout (ADR-0004).
# Run on windows-latest. Does not require admin.
# PackageKind: full = только полный zip; logic = только logic-zip из готового OutDir
# (без пересборки runtime); both = full layout + logic-zip.
param(
  [string]$OutDir = "dist/jazz-scribe",
  [string]$PythonVersion = "3.12.8",
  # 22.19.0+ understands NODE_USE_SYSTEM_CA, which jazz-scribe sets when the
  # corporate TLS chain is signed by an internal root (DLP/proxy). 22.12.0
  # ignored it and Chromium download died with SELF_SIGNED_CERT_IN_CHAIN.
  [string]$NodeVersion = "22.23.5",
  [switch]$SkipBrowser,
  [switch]$SkipGigaAM,
  [switch]$SkipZip,
  [ValidateSet("full", "logic", "both")][string]$PackageKind = "both",
  [switch]$SkipLogic,
  [string]$LogicBaseVersion = "",
  [string]$LogicBaseDir = "",
  [string]$LogicBaseZip = ""
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

if ($SkipLogic -and $PackageKind -eq "both") {
  $PackageKind = "full"
}

$Version = "0.0.0"
$PyProject = Get-Content (Join-Path $Root "pyproject.toml") -Raw
if ($PyProject -match 'version\s*=\s*"([^"]+)"') { $Version = $Matches[1] }

if (-not [System.IO.Path]::IsPathRooted($OutDir)) {
  $OutDir = Join-Path $Root $OutDir
}
Write-Host "Packaging jazz-scribe $Version → $OutDir (PackageKind=$PackageKind)"

$Cache = Join-Path $Root ".cache/portable"
New-Item -ItemType Directory -Force -Path $Cache | Out-Null

function Resolve-LogicBaseVersion {
  param(
    [string]$Explicit,
    [string]$TargetVersion,
    [string]$BaseDir
  )
  if (-not [string]::IsNullOrWhiteSpace($Explicit)) {
    return $Explicit.Trim().TrimStart('v', 'V')
  }
  if (-not [string]::IsNullOrWhiteSpace($BaseDir)) {
    $vf = Join-Path $BaseDir "VERSION"
    if (Test-Path -LiteralPath $vf) {
      $raw = (Get-Content -LiteralPath $vf -TotalCount 1).Trim().TrimStart('v', 'V')
      if ($raw -match '^\d+\.\d+\.\d+') { return $raw }
    }
  }
  # Консервативно: предыдущий git-тег (Q5: предпочтительно тот же fingerprint — проверяет CI/DevOps).
  try {
    $tag = & git -C $Root describe --tags --abbrev=0 2>$null
    if ($LASTEXITCODE -eq 0 -and $tag) {
      $t = ([string]$tag).Trim().TrimStart('v', 'V')
      if ($t -match '^\d+\.\d+\.\d+' -and $t -ne $TargetVersion) { return $t }
    }
  } catch { }
  throw ("Не удалось определить LogicBaseVersion. Укажите -LogicBaseVersion или -LogicBaseDir с VERSION.")
}

if ($PackageKind -eq "logic") {
  if (-not (Test-Path -LiteralPath $OutDir)) {
    throw "PackageKind=logic требует существующий OutDir (full layout): $OutDir"
  }
  $OutDir = (Resolve-Path -LiteralPath $OutDir).Path
  if (-not (Test-Path -LiteralPath (Join-Path $OutDir "jazz-scribe.cmd"))) {
    throw "OutDir не похож на portable layout (нет jazz-scribe.cmd): $OutDir"
  }
  Write-Host "Logic-only: runtime не пересобирается, используем OutDir как есть"
} else {
  if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
  New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
  $OutDir = (Resolve-Path $OutDir).Path
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "runtime\python") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "runtime\node") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "runtime\browser") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "models") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "meetings") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "logs") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "bridge") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $Root "wheels") -ErrorAction SilentlyContinue | Out-Null
}

function Get-Url([string]$Url, [string]$Dest) {
  if (Test-Path $Dest) { return }
  Write-Host "Downloading $Url"
  $attempt = 0
  $maxAttempts = 5
  $lastErr = $null
  while ($attempt -lt $maxAttempts) {
    $attempt++
    try {
      Invoke-WebRequest -Uri $Url -OutFile $Dest -UseBasicParsing
      return
    } catch {
      $lastErr = $_
      Write-Warning "Download failed (attempt $attempt/$maxAttempts): $($_.Exception.Message)"
      Start-Sleep -Seconds ([Math]::Min(30, [Math]::Pow(2, $attempt)))
    }
  }
  throw "Failed to download $Url after $maxAttempts attempts: $($lastErr.Exception.Message)"
}

function Test-PortableAsrImports {
  param(
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [Parameter(Mandatory = $true)][string]$Label,
    [switch]$RequireGigaAM
  )
  # Import the full ASR dependency surface Release smoke needs. Fail with the
  # first traceback so trim regressions are obvious (not a vague "gigaam missing").
  # Use a temp .py file — multiline `python -c` is fragile under Windows quoting.
  if ($RequireGigaAM) {
    $mods = @(
      "faster_whisper", "ctranslate2", "torch", "torchaudio", "numpy",
      "onnxruntime", "hydra", "omegaconf", "sentencepiece", "gigaam"
    )
    $okMsg = "portable ASR imports OK"
    $numpyGate = @"
import numpy
maj = int(str(numpy.__version__).split('.', 1)[0])
if maj >= 2:
    raise SystemExit(f'numpy {numpy.__version__} incompatible with onnxruntime 1.17.3; need numpy<2')
print(f'numpy_major={maj}')
"@
  } else {
    $mods = @("faster_whisper", "ctranslate2")
    $okMsg = "portable ASR imports OK (whisper-only)"
    $numpyGate = ""
  }
  $modList = ($mods | ForEach-Object { "'$_'" }) -join ", "
  $code = @"
import importlib
mods = [$modList]
for name in mods:
    mod = importlib.import_module(name)
    ver = getattr(mod, '__version__', 'ok')
    print(f'{name}={ver}')
$numpyGate
print('$okMsg')
"@
  $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("jazz-scribe-asr-imports-" + [guid]::NewGuid().ToString("n") + ".py")
  try {
    # utf8NoBOM on pwsh 6+; Windows PowerShell 5.1 UTF8 may add BOM (Python accepts it).
    $enc = if ($PSVersionTable.PSVersion.Major -ge 6) { "utf8NoBOM" } else { "UTF8" }
    Set-Content -LiteralPath $tmp -Value $code -Encoding $enc
    Write-Host "ASR import check ($Label)"
    & "$PythonExe" "$tmp"
    if ($LASTEXITCODE -ne 0) {
      throw "portable ASR import check failed ($Label)"
    }
  } finally {
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
  }
}

function Assert-Ps1Utf8BomIfNonAscii {
  # Windows PowerShell 5.1 reads UTF-8 without BOM as ANSI (CP1251 on RU).
  # Non-ASCII .ps1 in the portable zip must start with EF BB BF.
  param(
    [Parameter(Mandatory = $true)][string]$Path
  )
  if (-not (Test-Path -LiteralPath $Path)) {
    throw "Assert-Ps1Utf8BomIfNonAscii: file not found: $Path"
  }
  $full = (Resolve-Path -LiteralPath $Path).Path
  $bytes = [System.IO.File]::ReadAllBytes($full)
  $hasBom = $false
  if ($bytes.Length -ge 3) {
    if ($bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
      $hasBom = $true
    }
  }
  if ($hasBom) {
    return
  }
  $hasNonAscii = $false
  foreach ($b in $bytes) {
    if ($b -gt 127) {
      $hasNonAscii = $true
      break
    }
  }
  if ($hasNonAscii) {
    throw ("UTF-8 BOM required for non-ASCII PowerShell script (PS 5.1 ANSI parse): " + $full)
  }
}

function Assert-PackagedScriptsEncoding {
  param(
    [Parameter(Mandatory = $true)][string]$LayoutRoot
  )
  $ps1Files = @(Get-ChildItem -LiteralPath $LayoutRoot -Recurse -Filter "*.ps1" -File -ErrorAction SilentlyContinue)
  foreach ($f in $ps1Files) {
    Assert-Ps1Utf8BomIfNonAscii -Path $f.FullName
  }
}

function Copy-PortableUpdaterScripts {
  <#
  .SYNOPSIS
    Копирует updater + runtime_fingerprint twin в layout/scripts (portable zip).
  #>
  param(
    [Parameter(Mandatory = $true)][string]$RepoRoot,
    [Parameter(Mandatory = $true)][string]$LayoutRoot
  )
  $scriptsOut = Join-Path $LayoutRoot "scripts"
  New-Item -ItemType Directory -Force -Path $scriptsOut | Out-Null
  $names = @(
    "update-jazz-scribe.ps1",
    "update-jazz-scribe.cmd",
    "runtime_fingerprint.ps1"
  )
  foreach ($name in $names) {
    $src = Join-Path $RepoRoot ("scripts/" + $name)
    if (-not (Test-Path -LiteralPath $src)) {
      throw ("Copy-PortableUpdaterScripts: missing source " + $src)
    }
    Copy-Item -LiteralPath $src -Destination (Join-Path $scriptsOut $name) -Force
  }
  $fpOut = Join-Path $scriptsOut "runtime_fingerprint.ps1"
  if (-not (Test-Path -LiteralPath $fpOut)) {
    throw ("Copy-PortableUpdaterScripts: layout missing " + $fpOut)
  }
}

function Copy-PortableVCRuntime([string]$PyDir) {
  # torchaudio/lib/libtorchaudio.pyd imports VCOMP140.DLL (OpenMP) and the MSVC
  # runtime; torch_cpu.dll does not, so `import torch` succeeds and only
  # torchaudio fails. Build images (windows-latest) have these in System32 via
  # the Visual Studio toolchain, a clean Windows box does not — a zip that relies
  # on System32 is therefore not portable (issue: 0.1.23 self-check on a user
  # machine died on libtorchaudio.pyd with WinError 126).
  #
  # Copy them next to python.exe: the application directory precedes System32 in
  # the default DLL search order, so the zip becomes self-contained and no admin
  # rights or redistributable install are needed.
  if ($env:OS -ne "Windows_NT") {
    Write-Warning "Not Windows — skipping VC++ runtime DLL copy"
    return
  }
  $sys32 = Join-Path $env:SystemRoot "System32"
  $dlls = @("VCOMP140.DLL", "MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")
  foreach ($dll in $dlls) {
    $src = Join-Path $sys32 $dll
    if (-not (Test-Path -LiteralPath $src)) {
      throw ("Visual C++ runtime DLL missing on build image: $src. " +
        "torchaudio needs it; a zip built without it fails on clean Windows.")
    }
    Copy-Item -LiteralPath $src -Destination (Join-Path $PyDir $dll) -Force
    $size = (Get-Item -LiteralPath (Join-Path $PyDir $dll)).Length
    Write-Host ("VC++ runtime: {0} ({1:N0} bytes)" -f $dll, $size)
  }
}


function Remove-PortableBloat([string]$RootDir) {
  # Drop test suites / caches that are not needed at runtime (keeps zip smaller).
  # Keep pip/setuptools so field troubleshooting still works.
  #
  # NEVER delete directories named "testing" or "test":
  # - numpy.testing / torch.testing / sympy.testing are public runtime APIs
  #   (Release dry-run 47624763902: deleting torch/testing broke import torch → gigaam)
  # - only remove the conventional "tests/" suite folder under site-packages pkgs
  # Never strip children of ASR/runtime packages (defense in depth).
  $preservePkgs = @(
    "torch", "torchaudio", "numpy", "sympy", "gigaam",
    "faster_whisper", "ctranslate2", "onnxruntime", "onnx",
    "hydra", "omegaconf", "sentencepiece", "antlr4"
  )
  $site = Join-Path $RootDir "runtime\python\Lib\site-packages"
  if (Test-Path $site) {
    Get-ChildItem -Path $site -Directory -ErrorAction SilentlyContinue | ForEach-Object {
      if ($preservePkgs -contains $_.Name) { return }
      $p = Join-Path $_.FullName "tests"
      if (Test-Path $p) {
        Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue
      }
    }
    Get-ChildItem -Path $site -Filter "__pycache__" -Recurse -Directory -ErrorAction SilentlyContinue |
      Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  }
  foreach ($rel in @("runtime\node\include", "runtime\node\share")) {
    $p = Join-Path $RootDir $rel
    if (Test-Path $p) { Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue }
  }
  $nodeDir = Join-Path $RootDir "runtime\node"
  if (Test-Path $nodeDir) {
    Get-ChildItem -Path $nodeDir -File -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -match '^(CHANGELOG|README)' } |
      Remove-Item -Force -ErrorAction SilentlyContinue
  }
  $nm = Join-Path $RootDir "bridge\node_modules"
  if (Test-Path $nm) {
    Get-ChildItem -Path $nm -Recurse -File -ErrorAction SilentlyContinue |
      Where-Object {
        $_.Extension -in @(".md", ".map", ".ts") -or
        $_.Name -match '^(LICENSE|license|CHANGELOG|README|tsconfig\.json)' -or
        $_.Name.EndsWith(".d.ts")
      } |
      Remove-Item -Force -ErrorAction SilentlyContinue
  }
  # Torch CPU still ships large unused NVIDIA stubs if a CUDA wheel sneaks in.
  # Only remove known CUDA stub prefixes — never touch libtorch_cpu / c10 / etc.
  $torchLib = Join-Path $RootDir "runtime\python\Lib\site-packages\torch\lib"
  if (Test-Path $torchLib) {
    foreach ($filter in @("cudnn*", "cublas*", "cusparse*", "cufft*", "nvrtc*", "nvToolsExt*")) {
      Get-ChildItem -Path $torchLib -Filter $filter -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    }
  }
}

if ($PackageKind -ne "logic") {

# --- Embeddable CPython ---
$PyZipName = "python-$PythonVersion-embed-amd64.zip"
$PyZip = Join-Path $Cache $PyZipName
Get-Url "https://www.python.org/ftp/python/$PythonVersion/$PyZipName" $PyZip
Expand-Archive -Path $PyZip -DestinationPath (Join-Path $OutDir "runtime/python") -Force

$Pth = Get-ChildItem (Join-Path $OutDir "runtime/python") -Filter "python*._pth" | Select-Object -First 1
if ($null -eq $Pth) { throw "python ._pth not found in embed package" }
$PthText = Get-Content $Pth.FullName -Raw
if ($PthText -notmatch "(?m)^import site") {
  # Uncomment / append import site for pip + site-packages
  $PthText = $PthText -replace "(?m)^#import site", "import site"
  if ($PthText -notmatch "(?m)^import site") {
    $PthText = $PthText.TrimEnd() + "`r`nimport site`r`n"
  }
  if ($PthText -notmatch "Lib\\site-packages") {
    $PthText = $PthText.TrimEnd() + "`r`nLib\\site-packages`r`n"
  }
  Set-Content -Path $Pth.FullName -Value $PthText -NoNewline
}

$EmbedPy = Join-Path $OutDir "runtime\python\python.exe"
$GetPip = Join-Path $Cache "get-pip.py"
Get-Url "https://bootstrap.pypa.io/get-pip.py" $GetPip
& "$EmbedPy" "$GetPip" --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "get-pip failed" }

# Embeddable Python has no setuptools; build isolation also needs it preinstalled.
# pip is PINNED to the version baked into the 0.1.33 full zip (LogicBase): a floating pip
# (26.3 -> 26.3.1) changes runtime/python/Lib/site-packages/pip-*.dist-info and trips the O4
# fingerprint gate (release dry-run 48961033564). Bump only with an intentional runtime bump.
$PipPin = "26.3"
& "$EmbedPy" -m pip install --upgrade "pip==$PipPin" setuptools wheel --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "pip bootstrap (setuptools/wheel) failed" }
& "$EmbedPy" -m pip install --no-build-isolation "$Root" --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe failed" }

# Product ASR stack: Whisper (multilingual / EN fallback) + GigaAM (RU default via auto).
# Quote carefully: PowerShell treats $Root[asr-whisper] as an index expression.
Write-Host "Installing ASR extras: jazz-scribe[asr-whisper]"
# Pull the ASR stack through a constraints file instead of installing the
# floating package explicitly. An explicit `pip install hf_xet==X` marks the
# package as directly requested, which makes pip write an extra
# `dist-info/requested` marker and extend `dist-info/RECORD` — both are runtime
# files, so the O4 logic gate reads that as drift (only_in_current=requested,
# size_changed=record 701 -> 788) even though the binary is identical.
# Constraints keep hf_xet transitive, exactly as in the 0.1.29/0.1.30 builds.
# Mirrored in requirements/portable-asr.txt.
$ConstraintsFile = Join-Path $PSScriptRoot "..\requirements\portable-constraints.txt"
if (-not (Test-Path $ConstraintsFile)) { throw "constraints file missing: $ConstraintsFile" }
Write-Host "Using portable constraints: $ConstraintsFile (full freeze except explicit torch/torchaudio/numpy)"
$AsrReq = "{0}[asr-whisper]" -f $Root
& "$EmbedPy" -m pip install --no-build-isolation --no-warn-script-location -c $ConstraintsFile $AsrReq
if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe[asr-whisper] failed" }
if ($SkipGigaAM) {
  Write-Host "Skipping GigaAM/CPU torch (-SkipGigaAM); CI smoke uses Whisper-only zip"
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "after-whisper-install"
} else {
  # CPU-only torch/torchaudio first — default PyPI can pull multi-GB CUDA wheels.
  # Pins mirrored in requirements/portable-asr.txt (keep in sync).
  # Do NOT pass -c here: the PyTorch CPU index must not resolve the full freeze
  # set, and torch/torchaudio must keep their dist-info/requested markers.
  Write-Host "Installing CPU PyTorch 2.5.1 for GigaAM (pytorch.org cpu index)"
  & "$EmbedPy" -m pip install --no-warn-script-location `
    "torch==2.5.1" "torchaudio==2.5.1" `
    --index-url "https://download.pytorch.org/whl/cpu"
  if ($LASTEXITCODE -ne 0) { throw "pip install CPU torch/torchaudio failed" }
  Write-Host "Installing ASR extras: jazz-scribe[asr-gigaam]"
  $GigaReq = "{0}[asr-gigaam]" -f $Root
  # Same constraints as Whisper: GigaAM transitives (onnxruntime, hydra, …) must
  # not float between rebuilds either.
  & "$EmbedPy" -m pip install --no-build-isolation --no-warn-script-location -c $ConstraintsFile $GigaReq
  if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe[asr-gigaam] failed" }
  # gigaam pins onnxruntime==1.17.3 (NumPy 1.x ABI). Whisper/ctranslate2 may
  # have pulled numpy 2.x first — force a compatible pin before import checks.
  # Mirrored in requirements/portable-asr.txt.
  Write-Host "Pinning numpy<2 for onnxruntime 1.17.3 (gigaam)"
  & "$EmbedPy" -m pip install --no-warn-script-location "numpy>=1.26,<2"
  if ($LASTEXITCODE -ne 0) { throw "pip install numpy<2 failed" }
  # Must run before the import gate: the gate is what would otherwise fail with
  # the opaque "could not find module libtorchaudio.pyd" on a clean machine.
  Copy-PortableVCRuntime -PyDir (Join-Path $OutDir "runtime\python")
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "after-gigaam-install" -RequireGigaAM
}

# --- Portable Node ---
$NodeZipName = "node-v$NodeVersion-win-x64.zip"
$NodeZip = Join-Path $Cache $NodeZipName
Get-Url "https://nodejs.org/dist/v$NodeVersion/$NodeZipName" $NodeZip
$NodeExtract = Join-Path $Cache "node-extract"
if (Test-Path $NodeExtract) { Remove-Item -Recurse -Force $NodeExtract }
Expand-Archive -Path $NodeZip -DestinationPath $NodeExtract -Force
$NodeInner = Get-ChildItem $NodeExtract -Directory | Select-Object -First 1
Copy-Item -Path (Join-Path $NodeInner.FullName "*") -Destination (Join-Path $OutDir "runtime/node") -Recurse -Force

$NodeDir = Join-Path $OutDir "runtime\node"
$NodeExe = Join-Path $NodeDir "node.exe"
$NpmCli = Join-Path $NodeDir "node_modules\npm\bin\npm-cli.js"
if (-not (Test-Path $NodeExe)) { throw "portable node.exe missing: $NodeExe" }
if (-not (Test-Path $NpmCli)) { throw "portable npm-cli.js missing: $NpmCli" }
$BridgeDir = Join-Path $OutDir "bridge"
Copy-Item -Path (Join-Path $Root "bridge\*") -Destination $BridgeDir -Recurse -Force
if (-not (Test-Path (Join-Path $BridgeDir "package.json"))) {
  throw "bridge/package.json missing after copy"
}
# Prefer node + npm-cli.js (avoids pwsh/cmd quoting issues with npm.cmd).
$env:PATH = "$NodeDir;$env:PATH"
function Invoke-Npm {
  param([string[]]$NpmArgs)
  Write-Host ("npm " + ($NpmArgs -join " "))
  & "$NodeExe" "$NpmCli" @NpmArgs
  if ($LASTEXITCODE -ne 0) {
    throw "npm failed ($LASTEXITCODE): $($NpmArgs -join ' ')"
  }
}
Push-Location $BridgeDir
try {
  # Full install first so esbuild (devDependency) can build the browser host bundle.
  try {
    Invoke-Npm @("ci")
  } catch {
    Write-Host "npm ci failed; falling back to npm install"
    Invoke-Npm @("install")
  }
  Write-Host "Building bridge browser bundle (join_host.bundle.js)"
  Invoke-Npm @("run", "build:browser")
  if (-not (Test-Path (Join-Path $BridgeDir "browser\join_host.bundle.js"))) {
    throw "bridge/browser/join_host.bundle.js missing after build:browser"
  }
  # Prebuild live-selftest host ESM before prune (esbuild is a devDependency).
  $SelftestHost = Join-Path $BridgeDir "scripts\selftest_audio_spike_host.mjs"
  $SelftestEsm = Join-Path $BridgeDir "scripts\selftest_audio_spike_host.esm.js"
  if (Test-Path $SelftestHost) {
    Write-Host "Building selftest audio spike host bundle (selftest_audio_spike_host.esm.js)"
    $EsbuildExe = Join-Path $BridgeDir "node_modules\@esbuild\win32-x64\esbuild.exe"
    $EsbuildArgs = @(
      "$SelftestHost", "--bundle", "--format=esm", "--platform=browser",
      "--outfile=$SelftestEsm", "--log-override:direct-eval=silent"
    )
    if (Test-Path $EsbuildExe) {
      & "$EsbuildExe" @EsbuildArgs
    } else {
      # Fallback: npm script runner (esbuild bin may be a native PE named without .exe)
      Invoke-Npm (@("exec", "--", "esbuild") + $EsbuildArgs)
    }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $SelftestEsm)) {
      throw "selftest_audio_spike_host.esm.js missing after esbuild"
    }
  }
  Invoke-Npm @("prune", "--omit=dev")
  if (-not $SkipBrowser) {
    Write-Host "Installing Playwright Chromium into runtime/browser (best-effort)"
    $env:PLAYWRIGHT_BROWSERS_PATH = (Join-Path $OutDir "runtime\browser")
    & "$NodeExe" ".\node_modules\playwright-core\cli.js" install chromium
  }
} finally {
  Pop-Location
}

# --- App files ---
Copy-Item (Join-Path $Root "jazz-scribe.cmd") (Join-Path $OutDir "jazz-scribe.cmd") -Force
Copy-Item (Join-Path $Root "jazz-scribe.ps1") (Join-Path $OutDir "jazz-scribe.ps1") -Force
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $OutDir "LICENSE") -Force
Copy-Item (Join-Path $Root ".env.example") (Join-Path $OutDir ".env.example") -Force
Copy-Item (Join-Path $Root "packaging/README.txt") (Join-Path $OutDir "README.txt") -Force
Copy-Item (Join-Path $Root "packaging/models.manifest.json") (Join-Path $OutDir "models/manifest.json") -Force
# Ollama pin manifest only (binary NOT in full-zip; fetch via `llm ollama-install`).
$OllamaManifestDir = Join-Path $OutDir "packaging"
New-Item -ItemType Directory -Force -Path $OllamaManifestDir | Out-Null
Copy-Item (Join-Path $Root "packaging/ollama.manifest.json") (Join-Path $OllamaManifestDir "ollama.manifest.json") -Force
# Version marker for scripts/update-jazz-scribe.ps1
Set-Content -Path (Join-Path $OutDir "VERSION") -Value $Version -Encoding ASCII -NoNewline
# Portable self-update helpers (no admin) + fingerprint twin for logic gate
Copy-PortableUpdaterScripts -RepoRoot $Root -LayoutRoot $OutDir
# Fail the package build if a non-ASCII .ps1 landed in the layout without UTF-8 BOM.
Assert-PackagedScriptsEncoding -LayoutRoot $OutDir
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "docs/runbook") | Out-Null
Copy-Item (Join-Path $Root "docs/runbook/*") (Join-Path $OutDir "docs/runbook") -Recurse -Force
if (Test-Path (Join-Path $Root "prompts")) {
  Copy-Item (Join-Path $Root "prompts") (Join-Path $OutDir "prompts") -Recurse -Force
}
# Opt-in ASR glossary packs + flat map (product default polish stays in-code).
# Paths match user-guide: config\glossaries\manifest.toml, config\asr_glossary.toml
$configSrc = Join-Path $Root "config"
$configOut = Join-Path $OutDir "config"
if (Test-Path -LiteralPath (Join-Path $configSrc "asr_glossary.toml")) {
  New-Item -ItemType Directory -Force -Path $configOut | Out-Null
  Copy-Item -LiteralPath (Join-Path $configSrc "asr_glossary.toml") `
    -Destination (Join-Path $configOut "asr_glossary.toml") -Force
}
$glossSrc = Join-Path $configSrc "glossaries"
if (Test-Path -LiteralPath $glossSrc) {
  New-Item -ItemType Directory -Force -Path $configOut | Out-Null
  Copy-Item -LiteralPath $glossSrc -Destination (Join-Path $configOut "glossaries") -Recurse -Force
}
# P0/P1 portable docs paths (packaging/required-portable-paths.toml); glossaries above.
foreach ($cfgName in @("jazz-scribe.toml.example", "selftest.toml")) {
  $cfgFile = Join-Path $configSrc $cfgName
  if (Test-Path -LiteralPath $cfgFile) {
    New-Item -ItemType Directory -Force -Path $configOut | Out-Null
    Copy-Item -LiteralPath $cfgFile -Destination (Join-Path $configOut $cfgName) -Force
  }
}
$docsOut = Join-Path $OutDir "docs"
New-Item -ItemType Directory -Force -Path $docsOut | Out-Null
foreach ($cliDoc in @("cli-options-ru.md", "cli-options-en.md")) {
  $srcDoc = Join-Path $Root "docs\$cliDoc"
  if (Test-Path -LiteralPath $srcDoc) {
    Copy-Item -LiteralPath $srcDoc -Destination (Join-Path $docsOut $cliDoc) -Force
  }
}
$exSrc = Join-Path $Root "examples\mock-first-meeting"
if (Test-Path -LiteralPath $exSrc) {
  $exOutParent = Join-Path $OutDir "examples"
  New-Item -ItemType Directory -Force -Path $exOutParent | Out-Null
  Copy-Item -LiteralPath $exSrc -Destination (Join-Path $exOutParent "mock-first-meeting") -Recurse -Force
}
$reqPaths = Join-Path $Root "packaging\required-portable-paths.toml"
if (Test-Path -LiteralPath $reqPaths) {
  New-Item -ItemType Directory -Force -Path $OllamaManifestDir | Out-Null
  Copy-Item -LiteralPath $reqPaths -Destination (Join-Path $OllamaManifestDir "required-portable-paths.toml") -Force
}

# Pre-trim baseline (catches install issues before we blame trim).
if ($SkipGigaAM) {
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "pre-trim"
} else {
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "pre-trim" -RequireGigaAM
}

# Trim non-runtime bloat before self-check / zip.
Write-Host "Trimming portable bloat (tests/docs/caches)"
Remove-PortableBloat -RootDir $OutDir

# Post-trim must still import the same surface (trim regressions land here).
if ($SkipGigaAM) {
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "post-trim"
} else {
  Test-PortableAsrImports -PythonExe $EmbedPy -Label "post-trim" -RequireGigaAM
}

# --- Smoke ---
Write-Host "Running --self-check"
$env:JAZZ_SCRIBE_HOME = $OutDir
$env:PATH = "$(Join-Path $OutDir 'runtime\python');$(Join-Path $OutDir 'runtime\node');$env:PATH"
# Match portable launchers: UTF-8 stdio even on cp1252 runners / customer consoles.
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
if ($SkipGigaAM) {
  # CI Whisper-only smoke: do not fail portable self-check on missing GigaAM.
  $env:JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM = "1"
}
& "$EmbedPy" -m jazz_scribe self-check --app-home $OutDir
if ($LASTEXITCODE -ne 0) { throw "self-check failed" }

} # end PackageKind -ne logic

$DistDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

# Fingerprint канон = записи full-zip (path-size-v1), не обход OutDir:
# Compress-Archive может пропустить часть файлов (длинные пути и т.п.), а updater
# считает fingerprint по установленному дереву из zip.
$buildLogic = ($PackageKind -eq "logic") -or ($PackageKind -eq "both")
$buildFullZip = (($PackageKind -eq "full") -or ($PackageKind -eq "both")) -and (-not $SkipZip)
$fpPy = Join-Path $Root "scripts/runtime_fingerprint.py"
$buildPy = Join-Path $Root "scripts/build_logic_package.py"
$hostPy = $null
# Prefer a working interpreter: synthetic CI layouts may ship a dummy python.exe
# blob for fingerprint pairs; probing avoids treating it as hostPy (PS 5.1-safe).
$hostPyCandidates = @(
  (Join-Path $OutDir "runtime\python\python.exe"),
  (Join-Path $OutDir "runtime/python/python.exe")
)
$cmdPy = Get-Command python -ErrorAction SilentlyContinue
if ($null -ne $cmdPy -and -not [string]::IsNullOrWhiteSpace($cmdPy.Source)) {
  $hostPyCandidates += $cmdPy.Source
}
foreach ($candidate in $hostPyCandidates) {
  if (-not $candidate) { continue }
  if (-not (Test-Path -LiteralPath $candidate)) { continue }
  try {
    $probe = & $candidate -c "print(1)" 2>$null
    if ($LASTEXITCODE -eq 0 -and ("$probe").Trim() -eq "1") {
      $hostPy = $candidate
      break
    }
  } catch {
    # not a runnable interpreter — try next candidate
  }
}
if (($buildLogic -or $buildFullZip) -and (-not $hostPy)) {
  throw "Нет python для fingerprint/logic (ни в OutDir, ни в PATH)"
}

$ZipName = "jazz-scribe-$Version-win-x64.zip"
$ZipPath = Join-Path $DistDir $ZipName
$FullZipForFingerprint = $null

if ($buildFullZip) {
  # Placeholder RUNTIME_FINGERPRINT (не входит в path-size pairs) — затем sync из zip.
  Write-Host "Writing preliminary RUNTIME_FINGERPRINT from OutDir (will sync from full-zip)"
  & "$hostPy" "$fpPy" "$OutDir" --write
  if ($LASTEXITCODE -ne 0) { throw "runtime_fingerprint.py failed (preliminary)" }

  if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
  Compress-Archive -Path (Join-Path $OutDir "*") -DestinationPath $ZipPath -Force
  Write-Host "Wrote $ZipPath"

  Write-Host "Syncing RUNTIME_FINGERPRINT from full-zip entries (path-size-v1)"
  & "$hostPy" "$fpPy" --sync-from-zip "$ZipPath" --layout "$OutDir"
  if ($LASTEXITCODE -ne 0) { throw "runtime_fingerprint.py --sync-from-zip failed" }
  $FullZipForFingerprint = $ZipPath
} elseif ($buildLogic) {
  # PackageKind=logic: взять уже собранный full-zip ТОЙ ЖЕ версии, если есть.
  # Нельзя брать «первый попавшийся»: в dist/ может лежать чужой/устаревший zip
  # (например синтетический stub), и тогда отпечаток посчитается не по тому дереву.
  if (Test-Path -LiteralPath $ZipPath) {
    $FullZipForFingerprint = $ZipPath
  } else {
    $existing = Get-ChildItem -Path $DistDir -Filter "jazz-scribe-$Version-win-x64.zip" -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -notmatch '-logic\.zip$' } |
      Select-Object -First 1
    if ($null -ne $existing) {
      $FullZipForFingerprint = $existing.FullName
    }
  }
  if ($null -ne $FullZipForFingerprint) {
    Write-Host "Syncing RUNTIME_FINGERPRINT from existing full-zip: $FullZipForFingerprint"
    & "$hostPy" "$fpPy" --sync-from-zip "$FullZipForFingerprint" --layout "$OutDir"
    if ($LASTEXITCODE -ne 0) { throw "runtime_fingerprint.py --sync-from-zip failed" }
  } else {
    Write-Warning "Full-zip not found — fingerprint for logic-manifest falls back to OutDir walk"
    & "$hostPy" "$fpPy" "$OutDir" --write
    if ($LASTEXITCODE -ne 0) { throw "runtime_fingerprint.py failed" }
  }
}

if ($buildLogic) {
  $baseVer = Resolve-LogicBaseVersion -Explicit $LogicBaseVersion -TargetVersion $Version -BaseDir $LogicBaseDir
  Write-Host "Building logic package (base_version=$baseVer) without rebuilding runtime"
  $LogicZipName = "jazz-scribe-$Version-win-x64-logic.zip"
  $LogicZipPath = Join-Path $DistDir $LogicZipName
  $logicArgs = @(
    "$buildPy",
    "--out-dir", "$OutDir",
    "--version", "$Version",
    "--base-version", "$baseVer",
    "--out-zip", "$LogicZipPath",
    "--skip-fingerprint-file"
  )
  if ($null -ne $FullZipForFingerprint) {
    $logicArgs += @("--fingerprint-from-zip", "$FullZipForFingerprint")
  }
  if (-not [string]::IsNullOrWhiteSpace($LogicBaseDir)) {
    if (-not [System.IO.Path]::IsPathRooted($LogicBaseDir)) {
      $LogicBaseDir = Join-Path $Root $LogicBaseDir
    }
    $logicArgs += @("--base-dir", "$LogicBaseDir")
  }
  if (-not [string]::IsNullOrWhiteSpace($LogicBaseZip)) {
    if (-not [System.IO.Path]::IsPathRooted($LogicBaseZip)) {
      $LogicBaseZip = Join-Path $Root $LogicBaseZip
    }
    $logicArgs += @("--base-zip", "$LogicBaseZip")
  }
  & "$hostPy" @logicArgs
  $logicExit = $LASTEXITCODE
  if ($logicExit -eq 2) {
    # Q6: пустой delta — не публикуем logic-asset (консервативно).
    Write-Warning "Logic-пакет пуст (нет изменений относительно базы) — пропускаю публикацию logic-zip"
    if (Test-Path -LiteralPath $LogicZipPath) {
      Remove-Item -LiteralPath $LogicZipPath -Force
    }
  } elseif ($logicExit -ne 0) {
    throw "build_logic_package.py failed ($logicExit)"
  } else {
    Write-Host "Wrote $LogicZipPath"
    $verifyPy = Join-Path $Root "scripts/verify_logic_zip.py"
    & "$hostPy" "$verifyPy" "$LogicZipPath" --expect-version "$Version"
    if ($LASTEXITCODE -ne 0) { throw "verify_logic_zip.py failed" }
  }
}

Write-Host "Package OK"
