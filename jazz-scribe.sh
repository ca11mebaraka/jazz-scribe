#!/usr/bin/env bash
# Primary portable launcher for macOS arm64 (zip + shell MVP).
# Analog of jazz-scribe.cmd (ADR-0004 Windows). No sudo / no brew.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAZZ_SCRIBE_HOME="${JAZZ_SCRIBE_HOME:-$ROOT}"
export PATH="${JAZZ_SCRIBE_HOME}/runtime/python/bin:${JAZZ_SCRIBE_HOME}/runtime/python:${JAZZ_SCRIBE_HOME}/runtime/node/bin:${JAZZ_SCRIBE_HOME}/runtime/node:${PATH}"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
# Bundled Playwright Chromium lives under the portable layout.
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-${JAZZ_SCRIBE_HOME}/runtime/browser}"

PY=""
if [[ -x "${JAZZ_SCRIBE_HOME}/runtime/python/bin/python3" ]]; then
  PY="${JAZZ_SCRIBE_HOME}/runtime/python/bin/python3"
elif [[ -x "${JAZZ_SCRIBE_HOME}/runtime/python/bin/python" ]]; then
  PY="${JAZZ_SCRIBE_HOME}/runtime/python/bin/python"
elif [[ -x "${JAZZ_SCRIBE_HOME}/runtime/python/python3" ]]; then
  PY="${JAZZ_SCRIBE_HOME}/runtime/python/python3"
elif [[ -x "${JAZZ_SCRIBE_HOME}/runtime/python/python" ]]; then
  PY="${JAZZ_SCRIBE_HOME}/runtime/python/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PY="$(command -v python)"
else
  echo "jazz-scribe.sh: не найден Python (ожидался runtime/python/bin/python3)." >&2
  exit 127
fi

usage() {
  cat <<'EOF'
jazz-scribe portable launcher (macOS)

  ./jazz-scribe.sh --self-check
  ./jazz-scribe.sh doctor [--no-network] [--json]
  ./jazz-scribe.sh preflight [--asr auto] [--asr-profile balanced]
  ./jazz-scribe.sh --fetch-models [--profile fast|balanced|quality|smoke]
  ./jazz-scribe.sh live [--asr-profile balanced] [--asr-low-memory] [--room-url URL] [--no-ask-url]
  ./jazz-scribe.sh selftest [--mode offline|live] [--corpus smoke_ru] [--mp3-dir DIR] [--perfect-hyp] [--room-url URL]
  ./jazz-scribe.sh selftest-dual-join
  ./jazz-scribe.sh simulate [options]
  ./jazz-scribe.sh load-sim [--speakers N]
  ./jazz-scribe.sh meetings list|purge [options]
  ./jazz-scribe.sh serve-ingest [options]
  ./jazz-scribe.sh protocol [options]
  ./jazz-scribe.sh glossary [options]

Help / explain (passed through to Python):
  ./jazz-scribe.sh --explain
  ./jazz-scribe.sh --lang en --explain
  ./jazz-scribe.sh live --explain --asr-profile
  ./jazz-scribe.sh --lang en live -h
Full option tables: docs/cli-options-ru.md / docs/cli-options-en.md

Secrets via environment / .env only — never commit. See docs/runbook/README.md
EOF
}

if [[ "${1:-}" == "--self-check" ]]; then
  shift
  exec "$PY" -m jazz_scribe self-check --app-home "${JAZZ_SCRIBE_HOME}" "$@"
fi
if [[ "${1:-}" == "--fetch-models" ]]; then
  shift
  exec "$PY" -m jazz_scribe fetch-models --app-home "${JAZZ_SCRIBE_HOME}" "$@"
fi
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -eq 0 ]]; then
  usage
  exit 0
fi

exec "$PY" -m jazz_scribe "$@"
