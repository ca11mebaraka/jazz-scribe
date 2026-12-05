#!/usr/bin/env bash
# Mutation testing for polish / factory / config / dotenv / vad / memory (night QA).
# For vad+memory only, see scripts/run-mutmut-vad-memory.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python -m pip install -q mutmut
# Fresh mutants tree
rm -rf mutants .mutmut-cache 2>/dev/null || true
mutmut run
mutmut results || true
echo "run-mutmut-core: done (inspect mutmut results / survivors)"
