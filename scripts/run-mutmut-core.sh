#!/usr/bin/env bash
# Focused mutation testing for polish / factory / config / dotenv (night QA).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python -m pip install -q mutmut
# Fresh mutants tree
rm -rf mutants .mutmut-cache 2>/dev/null || true
mutmut run
mutmut results || true
echo "run-mutmut-core: done (inspect mutmut results / survivors)"
