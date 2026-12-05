#!/usr/bin/env bash
# Offline newbie mock: doctor → simulate → protocol.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(cd "$(dirname "$0")" && pwd)/out"
MEETINGS="$OUT/meetings"
MID="mock-first"
rm -rf "$OUT"
mkdir -p "$MEETINGS"
cd "$ROOT"
export PYTHONUTF8=1
# Doctor against the install/checkout (portable zip or repo root).
python3 -m jazz_scribe doctor --app-home "$ROOT" --no-network --min-free-mb 0.001
python3 -m jazz_scribe simulate --asr mock --meetings-root "$MEETINGS" --meeting-id "$MID" --protocol none
python3 -m jazz_scribe protocol "$MEETINGS/$MID" --provider none
python3 -m jazz_scribe meetings list --meetings-root "$MEETINGS"
echo "OK: artifacts in $MEETINGS/$MID"
