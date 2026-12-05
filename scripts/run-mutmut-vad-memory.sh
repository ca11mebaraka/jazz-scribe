#!/usr/bin/env bash
# Focused mutation testing for vad.py + asr/memory.py (night QA round 5).
# Narrows [tool.mutmut] source_paths temporarily, then restores pyproject.toml.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python3 -m pip install -q mutmut
python3 - <<'PY'
from pathlib import Path
import re

p = Path("pyproject.toml")
text = p.read_text(encoding="utf-8")
Path("/tmp/jazz-scribe-pyproject.mutmut.bak").write_text(text, encoding="utf-8")
new = re.sub(
    r"\[tool\.mutmut\]\nsource_paths = \[[^\]]+\]",
    """[tool.mutmut]
source_paths = [
  \"src/jazz_scribe/vad.py\",
  \"src/jazz_scribe/asr/memory.py\",
]""",
    text,
    count=1,
    flags=re.S,
)
new = re.sub(
    r"pytest_add_cli_args_test_selection = \[[^\]]+\]",
    """pytest_add_cli_args_test_selection = [
  \"tests/test_mutmut_vad_memory.py\",
  \"tests/test_asr_memory.py\",
  \"tests/test_asr_factory_vad.py\",
  \"tests/test_asr_auto_decode_vad.py\",
]""",
    new,
    count=1,
    flags=re.S,
)
p.write_text(new, encoding="utf-8")
print("mutmut: focused vad+memory source_paths")
PY
cleanup() {
  if [[ -f /tmp/jazz-scribe-pyproject.mutmut.bak ]]; then
    cp /tmp/jazz-scribe-pyproject.mutmut.bak "$ROOT/pyproject.toml"
    echo "mutmut: restored pyproject.toml"
  fi
}
trap cleanup EXIT
rm -rf mutants .mutmut-cache 2>/dev/null || true
mutmut run
mutmut results || true
echo "run-mutmut-vad-memory: done (inspect mutmut results / survivors)"
