#!/usr/bin/env python3
"""Fail if critical jazz-scribe packages fall below coverage floors.

Safe for CI: uses coverage.json produced by pytest-cov. Floors are set so a
healthy main stays green; raise them deliberately after night QA gains.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Global floor (omit evals_* / tts_cli via coverage omit) — keep below current ~75%.
GLOBAL_FAIL_UNDER = 70.0

# Per-area floors for night-QA critical modules.
CRITICAL: dict[str, float] = {
    "cli": 85.0,
    "asr": 85.0,
    "protocol_llm": 85.0,
    "postprocess": 85.0,
    "config": 85.0,
}


def _group(path: str) -> str | None:
    p = path.replace("\\", "/")
    if p.endswith("/cli.py") or p.endswith("jazz_scribe/cli.py"):
        return "cli"
    if "/asr/postprocess.py" in p or p.endswith("postprocess.py"):
        return "postprocess"
    if p.endswith("asr/config.py") or p.endswith("llm/config.py"):
        return "config"
    if "/asr/" in p:
        return "asr"
    if "/llm/" in p:
        return "protocol_llm"
    return None


def main() -> int:
    cov_path = Path(sys.argv[1] if len(sys.argv) > 1 else "coverage.json")
    if not cov_path.is_file():
        print(f"check-critical-coverage: missing {cov_path}", file=sys.stderr)
        return 2
    data = json.loads(cov_path.read_text(encoding="utf-8"))
    totals = data.get("totals") or {}
    global_pct = float(totals.get("percent_covered") or 0.0)
    print(f"global coverage: {global_pct:.1f}% (fail_under={GLOBAL_FAIL_UNDER})")
    if global_pct + 1e-9 < GLOBAL_FAIL_UNDER:
        print("FAIL: global coverage below floor", file=sys.stderr)
        return 1

    buckets: dict[str, list[int]] = {k: [0, 0] for k in CRITICAL}
    for path, info in (data.get("files") or {}).items():
        g = _group(path)
        if g is None:
            continue
        s = info.get("summary") or {}
        stmts = int(s.get("num_statements") or 0)
        miss = int(s.get("missing_lines") or 0)
        buckets[g][0] += stmts - miss
        buckets[g][1] += stmts

    failed = False
    for name, floor in CRITICAL.items():
        hit, total = buckets[name]
        pct = 100.0 * hit / total if total else 0.0
        status = "ok" if pct + 1e-9 >= floor else "FAIL"
        print(f"  {name}: {pct:.1f}% ({hit}/{total}) floor={floor} [{status}]")
        if status == "FAIL":
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
