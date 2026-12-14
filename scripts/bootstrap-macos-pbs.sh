#!/usr/bin/env bash
# Download + sha256-verify + extract pinned python-build-standalone into DEST.
# Used by package-macos.sh and the macos-15 CI job. Never uses system/brew Python.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIN_FILE="${PBS_PIN_FILE:-$ROOT/packaging/macos-python-build-standalone.pin}"
DEST="${1:-}"
CACHE="${2:-$ROOT/.cache/portable-macos}"

if [[ -z "$DEST" ]]; then
  echo "usage: bootstrap-macos-pbs.sh DEST_DIR [CACHE_DIR]" >&2
  exit 2
fi

if [[ ! -f "$PIN_FILE" ]]; then
  echo "bootstrap-macos-pbs.sh: не найден пин PBS: $PIN_FILE" >&2
  exit 1
fi

# shellcheck disable=SC1090
# Parse KEY=VALUE lines (ignore comments / blanks).
PBS_TAG=""
PYTHON_VERSION=""
ARCHIVE_NAME=""
SHA256=""
URL=""
while IFS= read -r line || [[ -n "$line" ]]; do
  line="${line%%#*}"
  # trim spaces
  line="${line#"${line%%[![:space:]]*}"}"
  line="${line%"${line##*[![:space:]]}"}"
  [[ -z "$line" ]] && continue
  key="${line%%=*}"
  val="${line#*=}"
  case "$key" in
    pbs_tag) PBS_TAG="$val" ;;
    python_version) PYTHON_VERSION="$val" ;;
    archive_name) ARCHIVE_NAME="$val" ;;
    sha256) SHA256="$val" ;;
    url) URL="$val" ;;
  esac
done <"$PIN_FILE"

if [[ -z "$ARCHIVE_NAME" || -z "$SHA256" || -z "$URL" ]]; then
  echo "bootstrap-macos-pbs.sh: пин PBS неполный (нужны archive_name, sha256, url)." >&2
  exit 1
fi

mkdir -p "$CACHE" "$DEST"
TGZ="$CACHE/$ARCHIVE_NAME"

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
  echo "Не удалось скачать $url" >&2
  exit 1
}

download "$URL" "$TGZ"

got=""
if command -v sha256sum >/dev/null 2>&1; then
  got="$(sha256sum "$TGZ" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  got="$(shasum -a 256 "$TGZ" | awk '{print $1}')"
else
  echo "bootstrap-macos-pbs.sh: нет sha256sum/shasum для проверки пина PBS." >&2
  exit 1
fi

if [[ "$got" != "$SHA256" ]]; then
  echo "bootstrap-macos-pbs.sh: sha256 PBS не совпал." >&2
  echo "  файл: $TGZ" >&2
  echo "  ожидали: $SHA256" >&2
  echo "  получили: $got" >&2
  rm -f "$TGZ"
  exit 1
fi
echo "PBS sha256 OK ($ARCHIVE_NAME) python=${PYTHON_VERSION} tag=${PBS_TAG}"

EXTRACT="$CACHE/pbs-extract-$$"
rm -rf "$EXTRACT"
mkdir -p "$EXTRACT"
tar -xzf "$TGZ" -C "$EXTRACT"
if [[ -d "$EXTRACT/python" ]]; then
  cp -R "$EXTRACT/python/." "$DEST/"
else
  inner="$(find "$EXTRACT" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  cp -R "${inner}/." "$DEST/"
fi
rm -rf "$EXTRACT"

PY="$DEST/bin/python3"
if [[ ! -x "$PY" ]]; then
  echo "bootstrap-macos-pbs.sh: после распаковки нет исполняемого $PY" >&2
  echo "Вендоренный python-build-standalone обязателен; системный/brew Python запрещены." >&2
  exit 1
fi
echo "PBS ready: $PY ($("$PY" -c 'import sys; print(sys.version.split()[0])'))"
