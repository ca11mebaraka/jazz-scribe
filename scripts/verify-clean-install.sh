#!/usr/bin/env bash
# Verify a clean editable install from pinned CI requirements (Linux/macOS CI/dev).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
TMP="${TMPDIR:-/tmp}/jazz-scribe-clean-$$"
python3 -m venv "$TMP/venv"
# shellcheck disable=SC1091
source "$TMP/venv/bin/activate"
python -m pip install -U pip
python -m pip install -r requirements/ci.txt
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m pytest -q
python scripts/scan-secrets.py --fail
python -c "import jazz_scribe; print('jazz_scribe', jazz_scribe.__version__)"
deactivate
rm -rf "$TMP"
echo "verify-clean-install: OK"
