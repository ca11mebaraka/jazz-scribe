#!/usr/bin/env bash
# Build portable jazz-scribe-<ver>-macos-arm64 layout (zip + shell MVP).
# Run on macOS Apple Silicon. Does not require sudo or Homebrew.
#
# See docs/design/macos-mvp-packaging-ru.md for format rationale.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

OUT_DIR="${OUT_DIR:-dist/jazz-scribe-macos}"
PYTHON_VERSION="${PYTHON_VERSION:-3.12.16}"
PBS_TAG="${PBS_TAG:-20261208}"
NODE_VERSION="${NODE_VERSION:-22.23.5}"
SKIP_BROWSER=0
SKIP_GIGAAM=0
SKIP_ZIP=0
ALLOW_NON_DARWIN=0

usage() {
  cat <<'EOF'
Usage: scripts/package-macos.sh [options]

  --out-dir DIR          Layout directory (default: dist/jazz-scribe-macos)
  --python-version VER   CPython X.Y.Z for python-build-standalone (default 3.12.16)
  --pbs-tag TAG          PBS release tag YYYYMMDD (default 20261208)
  --node-version VER     Node.js version (default 22.23.5)
  --skip-browser         Do not install Playwright Chromium
  --skip-gigaam          Whisper-only (skip torch/gigaam stack)
  --skip-zip             Build layout only, do not write dist/*.zip
  --allow-non-darwin     Allow running off macOS (downloads only; pip into
                         Darwin Python will fail — for dry experiments)
  -h, --help             Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --python-version) PYTHON_VERSION="$2"; shift 2 ;;
    --pbs-tag) PBS_TAG="$2"; shift 2 ;;
    --node-version) NODE_VERSION="$2"; shift 2 ;;
    --skip-browser) SKIP_BROWSER=1; shift ;;
    --skip-gigaam) SKIP_GIGAAM=1; shift ;;
    --skip-zip) SKIP_ZIP=1; shift ;;
    --allow-non-darwin) ALLOW_NON_DARWIN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ "$(uname -s)" != "Darwin" && "$ALLOW_NON_DARWIN" -ne 1 ]]; then
  echo "package-macos.sh: нужен macOS (Darwin). Полная сборка требует Apple Silicon runner." >&2
  echo "Подсказка: --allow-non-darwin только для экспериментов; pip в Darwin-Python на Linux не работает." >&2
  exit 1
fi

if [[ "$(uname -s)" == "Darwin" && "$(uname -m)" != "arm64" ]]; then
  echo "package-macos.sh: целевой артефакт — macos-arm64; хост $(uname -m) не поддержан в MVP." >&2
  exit 1
fi

VERSION="0.0.0"
if [[ -f "$ROOT/pyproject.toml" ]]; then
  VERSION="$(sed -n 's/^version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$ROOT/pyproject.toml" | head -n 1)"
  VERSION="${VERSION:-0.0.0}"
fi

if [[ "$OUT_DIR" != /* ]]; then
  OUT_DIR="$ROOT/$OUT_DIR"
fi

echo "Packaging jazz-scribe ${VERSION} → ${OUT_DIR} (macos-arm64)"

CACHE="$ROOT/.cache/portable-macos"
mkdir -p "$CACHE"

download() {
  local url="$1"
  local dest="$2"
  if [[ -f "$dest" ]]; then
    return 0
  fi
  echo "Downloading $url"
  local attempt=0
  local max=5
  while [[ $attempt -lt $max ]]; do
    attempt=$((attempt + 1))
    if curl -fL --retry 3 --retry-delay 2 -o "${dest}.partial" "$url"; then
      mv "${dest}.partial" "$dest"
      return 0
    fi
    echo "Download failed (attempt ${attempt}/${max})" >&2
    sleep $((attempt * 2))
  done
  echo "Failed to download $url" >&2
  exit 1
}

rm -rf "$OUT_DIR"
mkdir -p \
  "$OUT_DIR/runtime/python" \
  "$OUT_DIR/runtime/node" \
  "$OUT_DIR/runtime/browser" \
  "$OUT_DIR/models" \
  "$OUT_DIR/meetings" \
  "$OUT_DIR/logs" \
  "$OUT_DIR/bridge"

# --- python-build-standalone (no sudo / no brew) ---
PBS_NAME="cpython-${PYTHON_VERSION}+${PBS_TAG}-aarch64-apple-darwin-install_only.tar.gz"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${PBS_NAME}"
PBS_TGZ="$CACHE/$PBS_NAME"
download "$PBS_URL" "$PBS_TGZ"
PBS_EXTRACT="$CACHE/pbs-extract"
rm -rf "$PBS_EXTRACT"
mkdir -p "$PBS_EXTRACT"
tar -xzf "$PBS_TGZ" -C "$PBS_EXTRACT"
# install_only lays out either ./python/… or a single top-level python dir
if [[ -d "$PBS_EXTRACT/python" ]]; then
  cp -R "$PBS_EXTRACT/python/." "$OUT_DIR/runtime/python/"
else
  inner="$(find "$PBS_EXTRACT" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  cp -R "${inner}/." "$OUT_DIR/runtime/python/"
fi

EMBED_PY=""
for cand in \
  "$OUT_DIR/runtime/python/bin/python3" \
  "$OUT_DIR/runtime/python/bin/python"
do
  if [[ -x "$cand" ]]; then
    EMBED_PY="$cand"
    break
  fi
done
if [[ -z "$EMBED_PY" ]]; then
  echo "portable python3 missing under runtime/python/bin" >&2
  exit 1
fi

"$EMBED_PY" -m ensurepip --upgrade || true
"$EMBED_PY" -m pip install --upgrade pip setuptools wheel --no-warn-script-location
"$EMBED_PY" -m pip install --no-build-isolation "$ROOT" --no-warn-script-location

CONSTRAINTS="$ROOT/requirements/macos-constraints.txt"
if [[ ! -f "$CONSTRAINTS" ]]; then
  echo "constraints missing: $CONSTRAINTS" >&2
  exit 1
fi

echo "Installing ASR extras: jazz-scribe[asr-whisper] (-c macos-constraints)"
"$EMBED_PY" -m pip install --no-build-isolation --no-warn-script-location \
  -c "$CONSTRAINTS" "${ROOT}[asr-whisper]"

if [[ "$SKIP_GIGAAM" -eq 1 ]]; then
  echo "Skipping GigaAM/torch (--skip-gigaam)"
else
  echo "Installing PyPI torch/torchaudio 2.5.1 (macos arm64, not +cpu) + asr-gigaam"
  "$EMBED_PY" -m pip install --no-warn-script-location \
    -c "$CONSTRAINTS" "torch==2.5.1" "torchaudio==2.5.1"
  "$EMBED_PY" -m pip install --no-build-isolation --no-warn-script-location \
    -c "$CONSTRAINTS" "${ROOT}[asr-gigaam]"
  "$EMBED_PY" -m pip install --no-warn-script-location "numpy>=1.26,<2"
fi

test_asr_imports() {
  local label="$1"
  local require_gigaam="${2:-0}"
  echo "ASR import check ($label)"
  if [[ "$require_gigaam" -eq 1 ]]; then
    "$EMBED_PY" - <<'PY'
import importlib
mods = [
    "faster_whisper", "ctranslate2", "torch", "torchaudio", "numpy",
    "onnxruntime", "hydra", "omegaconf", "sentencepiece", "gigaam", "av",
]
for name in mods:
    mod = importlib.import_module(name)
    print(f"{name}={getattr(mod, '__version__', 'ok')}")
maj = int(str(__import__('numpy').__version__).split(".", 1)[0])
if maj >= 2:
    raise SystemExit(f"numpy {__import__('numpy').__version__} incompatible with onnxruntime 1.17.3; need numpy<2")
print("portable ASR imports OK")
PY
  else
    "$EMBED_PY" - <<'PY'
import importlib
for name in ("faster_whisper", "ctranslate2", "av"):
    mod = importlib.import_module(name)
    print(f"{name}={getattr(mod, '__version__', 'ok')}")
print("portable ASR imports OK (whisper-only)")
PY
  fi
}

if [[ "$SKIP_GIGAAM" -eq 1 ]]; then
  test_asr_imports "after-whisper-install" 0
else
  test_asr_imports "after-gigaam-install" 1
fi

# --- Portable Node (darwin-arm64) ---
NODE_TGZ_NAME="node-v${NODE_VERSION}-darwin-arm64.tar.gz"
NODE_URL="https://nodejs.org/dist/v${NODE_VERSION}/${NODE_TGZ_NAME}"
NODE_TGZ="$CACHE/$NODE_TGZ_NAME"
download "$NODE_URL" "$NODE_TGZ"
NODE_EXTRACT="$CACHE/node-extract"
rm -rf "$NODE_EXTRACT"
mkdir -p "$NODE_EXTRACT"
tar -xzf "$NODE_TGZ" -C "$NODE_EXTRACT"
NODE_INNER="$(find "$NODE_EXTRACT" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
cp -R "${NODE_INNER}/." "$OUT_DIR/runtime/node/"

NODE_BIN="$OUT_DIR/runtime/node/bin/node"
NPM_CLI="$OUT_DIR/runtime/node/lib/node_modules/npm/bin/npm-cli.js"
if [[ ! -x "$NODE_BIN" ]]; then
  echo "portable node missing: $NODE_BIN" >&2
  exit 1
fi
if [[ ! -f "$NPM_CLI" ]]; then
  # Some layouts keep npm under node_modules at prefix root
  if [[ -f "$OUT_DIR/runtime/node/node_modules/npm/bin/npm-cli.js" ]]; then
    NPM_CLI="$OUT_DIR/runtime/node/node_modules/npm/bin/npm-cli.js"
  else
    echo "portable npm-cli.js missing" >&2
    exit 1
  fi
fi

cp -R "$ROOT/bridge/." "$OUT_DIR/bridge/"
if [[ ! -f "$OUT_DIR/bridge/package.json" ]]; then
  echo "bridge/package.json missing after copy" >&2
  exit 1
fi

export PATH="$OUT_DIR/runtime/node/bin:$PATH"
invoke_npm() {
  echo "npm $*"
  "$NODE_BIN" "$NPM_CLI" "$@"
}

pushd "$OUT_DIR/bridge" >/dev/null
if ! invoke_npm ci; then
  echo "npm ci failed; falling back to npm install"
  invoke_npm install
fi
echo "Building bridge browser bundle (join_host.bundle.js)"
invoke_npm run build:browser
if [[ ! -f "$OUT_DIR/bridge/browser/join_host.bundle.js" ]]; then
  echo "bridge/browser/join_host.bundle.js missing after build:browser" >&2
  exit 1
fi
SELFTEST_HOST="$OUT_DIR/bridge/scripts/selftest_audio_spike_host.mjs"
SELFTEST_ESM="$OUT_DIR/bridge/scripts/selftest_audio_spike_host.esm.js"
if [[ -f "$SELFTEST_HOST" ]]; then
  echo "Building selftest audio spike host bundle"
  ESBUILD="$OUT_DIR/bridge/node_modules/@esbuild/darwin-arm64/bin/esbuild"
  if [[ -x "$ESBUILD" ]]; then
    "$ESBUILD" "$SELFTEST_HOST" --bundle --format=esm --platform=browser \
      --outfile="$SELFTEST_ESM" --log-override:direct-eval=silent
  else
    invoke_npm exec -- esbuild "$SELFTEST_HOST" --bundle --format=esm --platform=browser \
      --outfile="$SELFTEST_ESM" --log-override:direct-eval=silent
  fi
  if [[ ! -f "$SELFTEST_ESM" ]]; then
    echo "selftest_audio_spike_host.esm.js missing after esbuild" >&2
    exit 1
  fi
fi
invoke_npm prune --omit=dev
if [[ "$SKIP_BROWSER" -eq 0 ]]; then
  echo "Installing Playwright Chromium into runtime/browser"
  export PLAYWRIGHT_BROWSERS_PATH="$OUT_DIR/runtime/browser"
  "$NODE_BIN" ./node_modules/playwright-core/cli.js install chromium
fi
popd >/dev/null

# --- App files ---
install -m 0755 "$ROOT/jazz-scribe.sh" "$OUT_DIR/jazz-scribe.sh"
cp "$ROOT/LICENSE" "$OUT_DIR/LICENSE"
cp "$ROOT/.env.example" "$OUT_DIR/.env.example"
if [[ -f "$ROOT/packaging/README-macos.txt" ]]; then
  cp "$ROOT/packaging/README-macos.txt" "$OUT_DIR/README.txt"
elif [[ -f "$ROOT/README-macos.md" ]]; then
  cp "$ROOT/README-macos.md" "$OUT_DIR/README.txt"
fi
cp "$ROOT/packaging/models.manifest.json" "$OUT_DIR/models/manifest.json"
printf '%s' "$VERSION" >"$OUT_DIR/VERSION"
# No updater / no RUNTIME_FINGERPRINT / no logic channel on macOS MVP.
mkdir -p "$OUT_DIR/docs/runbook"
if [[ -d "$ROOT/docs/runbook" ]]; then
  cp -R "$ROOT/docs/runbook/." "$OUT_DIR/docs/runbook/"
fi
if [[ -d "$ROOT/prompts" ]]; then
  cp -R "$ROOT/prompts" "$OUT_DIR/prompts"
fi
if [[ -f "$ROOT/README-macos.md" ]]; then
  cp "$ROOT/README-macos.md" "$OUT_DIR/README-macos.md"
fi

# Light trim (keep pip/setuptools; drop caches)
find "$OUT_DIR/runtime/python" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$OUT_DIR/runtime/node/include" "$OUT_DIR/runtime/node/share" 2>/dev/null || true

if [[ "$SKIP_GIGAAM" -eq 1 ]]; then
  export JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM=1
  test_asr_imports "post-trim" 0
else
  test_asr_imports "post-trim" 1
fi

echo "Running --self-check"
export JAZZ_SCRIBE_HOME="$OUT_DIR"
export PATH="$OUT_DIR/runtime/python/bin:$OUT_DIR/runtime/node/bin:$PATH"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
"$EMBED_PY" -m jazz_scribe self-check --app-home "$OUT_DIR"

DIST_DIR="$ROOT/dist"
mkdir -p "$DIST_DIR"
ZIP_NAME="jazz-scribe-${VERSION}-macos-arm64.zip"
ZIP_PATH="$DIST_DIR/$ZIP_NAME"
if [[ "$SKIP_ZIP" -eq 0 ]]; then
  rm -f "$ZIP_PATH"
  # zip from inside layout so archive root has jazz-scribe.sh at top level
  (
    cd "$OUT_DIR"
    zip -qry "$ZIP_PATH" .
  )
  echo "Wrote $ZIP_PATH"
fi

echo "Package OK (macos-arm64)"
