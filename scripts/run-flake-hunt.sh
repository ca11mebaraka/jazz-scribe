#!/usr/bin/env bash
# Flake hunt: pytest-randomly + xdist across N seeds (default 10).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
N="${1:-10}"
JOBS="${PYTEST_XDIST_N:-auto}"
SEEDS=(1 7 11 22 33 42 55 66 77 88 99 123 4123 2026 999)
fail=0
pass=0
for ((i=0; i<N && i<${#SEEDS[@]}; i++)); do
  seed="${SEEDS[$i]}"
  echo "==> flake hunt seed=$seed (-n $JOBS)"
  if python -m pytest -q -n "$JOBS" --randomly-seed="$seed"; then
    pass=$((pass+1))
  else
    echo "FAIL seed=$seed" >&2
    fail=$((fail+1))
    break
  fi
done
echo "flake-hunt: pass=$pass fail=$fail (requested=$N)"
exit "$fail"
