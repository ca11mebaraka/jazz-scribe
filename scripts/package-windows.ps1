# Build portable jazz-scribe-<ver>-win-x64 layout (ADR-0004).
# Run on windows-latest. Does not require admin.
param(
  [string]$OutDir = "dist/jazz-scribe",
  [string]$PythonVersion = "3.12.8",
  [string]$NodeVersion = "22.12.0",
  [switch]$SkipBrowser,
  [switch]$SkipGigaAM,
  [switch]$SkipZip
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

$Version = "0.0.0"
$PyProject = Get-Content (Join-Path $Root "pyproject.toml") -Raw
if ($PyProject -match 'version\s*=\s*"([^"]+)"') { $Version = $Matches[1] }

if (-not [System.IO.Path]::IsPathRooted($OutDir)) {
  $OutDir = Join-Path $Root $OutDir
}
Write-Host "Packaging jazz-scribe $Version → $OutDir"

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

$Cache = Join-Path $Root ".cache/portable"
New-Item -ItemType Directory -Force -Path $Cache | Out-Null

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

function Remove-PortableBloat([string]$RootDir) {
  # Drop docs/tests/caches that are not needed at runtime (keeps zip smaller).
  # Keep pip/setuptools so field troubleshooting still works.
  $site = Join-Path $RootDir "runtime\python\Lib\site-packages"
  if (Test-Path $site) {
    Get-ChildItem -Path $site -Directory -ErrorAction SilentlyContinue | ForEach-Object {
      foreach ($name in @("tests", "test", "testing")) {
        $p = Join-Path $_.FullName $name
        if (Test-Path $p) {
          Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue
        }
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
  $torchLib = Join-Path $RootDir "runtime\python\Lib\site-packages\torch\lib"
  if (Test-Path $torchLib) {
    foreach ($filter in @("cudnn*", "cublas*", "cusparse*", "cufft*", "nvrtc*", "nvToolsExt*")) {
      Get-ChildItem -Path $torchLib -Filter $filter -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    }
  }
}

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
& "$EmbedPy" -m pip install --upgrade pip setuptools wheel --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "pip bootstrap (setuptools/wheel) failed" }
& "$EmbedPy" -m pip install --no-build-isolation "$Root" --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe failed" }

# Product ASR stack: Whisper (multilingual / EN fallback) + GigaAM (RU default via auto).
# Quote carefully: PowerShell treats $Root[asr-whisper] as an index expression.
Write-Host "Installing ASR extras: jazz-scribe[asr-whisper]"
$AsrReq = "{0}[asr-whisper]" -f $Root
& "$EmbedPy" -m pip install --no-build-isolation $AsrReq --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe[asr-whisper] failed" }
& "$EmbedPy" -c "import faster_whisper; print('faster_whisper', faster_whisper.__version__)"
if ($LASTEXITCODE -ne 0) { throw "import faster_whisper failed after ASR install" }

if ($SkipGigaAM) {
  Write-Host "Skipping GigaAM/CPU torch (-SkipGigaAM); CI smoke uses Whisper-only zip"
} else {
  # CPU-only torch/torchaudio first — default PyPI can pull multi-GB CUDA wheels.
  # Pins mirrored in requirements/portable-asr.txt (keep in sync).
  # torch 2.13.0 = nearest pip-audit-clean; torchaudio 2.11.0 = latest CPU-index pair.
  # PyPI gigaam 0.1.0 still caps torch<=2.5.1 — install upstream GigaAM 1.0.0 from git
  # (torch optional >=2.6) until a PyPI release accepts the new torch pin.
  Write-Host "Installing CPU PyTorch 2.13.0 + torchaudio 2.11.0 for GigaAM (pytorch.org cpu index)"
  & "$EmbedPy" -m pip install --no-warn-script-location `
    "torch==2.13.0" "torchaudio==2.11.0" `
    --index-url "https://download.pytorch.org/whl/cpu"
  if ($LASTEXITCODE -ne 0) { throw "pip install CPU torch/torchaudio failed" }
  Write-Host "Installing GigaAM from upstream git (1.0.0; avoids PyPI torch<=2.5.1 cap)"
  & "$EmbedPy" -m pip install --no-build-isolation --no-warn-script-location `
    "gigaam @ git+https://github.com/salute-developers/GigaAM.git"
  if ($LASTEXITCODE -ne 0) { throw "pip install gigaam (git) failed" }
  # Keep jazz-scribe editable metadata aware of the extra without re-resolving PyPI gigaam.
  $GigaReq = "{0}[asr-gigaam]" -f $Root
  & "$EmbedPy" -m pip install --no-build-isolation --no-deps $GigaReq --no-warn-script-location
  if ($LASTEXITCODE -ne 0) { throw "pip install jazz-scribe[asr-gigaam] --no-deps failed" }
  & "$EmbedPy" -c "import gigaam, torch; print('gigaam OK torch', torch.__version__)"
  if ($LASTEXITCODE -ne 0) { throw "import gigaam failed after ASR install" }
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
# Version marker for scripts/update-jazz-scribe.ps1
Set-Content -Path (Join-Path $OutDir "VERSION") -Value $Version -Encoding ASCII -NoNewline
# Portable self-update helpers (no admin)
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "scripts") | Out-Null
Copy-Item (Join-Path $Root "scripts/update-jazz-scribe.ps1") (Join-Path $OutDir "scripts/update-jazz-scribe.ps1") -Force
Copy-Item (Join-Path $Root "scripts/update-jazz-scribe.cmd") (Join-Path $OutDir "scripts/update-jazz-scribe.cmd") -Force
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir "docs/runbook") | Out-Null
Copy-Item (Join-Path $Root "docs/runbook/*") (Join-Path $OutDir "docs/runbook") -Recurse -Force
if (Test-Path (Join-Path $Root "prompts")) {
  Copy-Item (Join-Path $Root "prompts") (Join-Path $OutDir "prompts") -Recurse -Force
}

# Trim non-runtime bloat before self-check / zip (safe: import paths unchanged).
Write-Host "Trimming portable bloat (tests/docs/caches)"
Remove-PortableBloat -RootDir $OutDir

# --- Smoke ---
Write-Host "Running --self-check"
$env:JAZZ_SCRIBE_HOME = $OutDir
$env:PATH = "$(Join-Path $OutDir 'runtime\python');$(Join-Path $OutDir 'runtime\node');$env:PATH"
if ($SkipGigaAM) {
  # CI Whisper-only smoke: do not fail portable self-check on missing GigaAM.
  $env:JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM = "1"
}
& "$EmbedPy" -m jazz_scribe self-check --app-home $OutDir
if ($LASTEXITCODE -ne 0) { throw "self-check failed" }
if ($SkipGigaAM) {
  & "$EmbedPy" -c "import faster_whisper, ctranslate2; print('ASR stack OK (whisper-only CI smoke)')"
} else {
  & "$EmbedPy" -c "import faster_whisper, ctranslate2, gigaam; print('ASR stack OK (whisper+gigaam)')"
}
if ($LASTEXITCODE -ne 0) { throw "ASR stack import failed in packaged runtime" }

if (-not $SkipZip) {
  $ZipName = "jazz-scribe-$Version-win-x64.zip"
  $DistDir = Join-Path $Root "dist"
  $ZipPath = Join-Path $DistDir $ZipName
  New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
  if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
  Compress-Archive -Path (Join-Path $OutDir "*") -DestinationPath $ZipPath -Force
  Write-Host "Wrote $ZipPath"
}

Write-Host "Package OK"
