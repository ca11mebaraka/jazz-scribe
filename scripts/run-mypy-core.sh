#!/usr/bin/env bash
# Soft mypy baseline for core modules (Round 8).
# Exit 0 when clean; non-zero on type errors — CI marks this step continue-on-error
# so the baseline is visible without blocking on remaining legacy code.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
# Allowlist: meeting store, settings/config, cli, protocol schema/builder, logging.
MODULES=(
  src/jazz_scribe/meeting_store.py
  src/jazz_scribe/settings.py
  src/jazz_scribe/logging_setup.py
  src/jazz_scribe/asr/config.py
  src/jazz_scribe/llm/config.py
  src/jazz_scribe/llm/schema.py
  src/jazz_scribe/cli.py
)
exec python -m mypy --config-file pyproject.toml "${MODULES[@]}"
