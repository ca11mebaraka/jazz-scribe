#!/usr/bin/env python3
"""Nightly SOVA WER regression watch vs frozen baseline.

Compares a selftest-report.json against
``evals/baselines/sova-gigaam-wer-watch.json``.

Exit 0 = ok / skipped; exit 1 = regression beyond tolerance.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "evals" / "baselines" / "sova-gigaam-wer-watch.json"


def load_baseline(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_wer(report: dict[str, Any]) -> float | None:
    metrics = report.get("metrics") or {}
    if "wer" in metrics:
        return float(metrics["wer"])
    if "wer" in report:
        return float(report["wer"])
    return None


def check_regression(
    *,
    measured_wer: float,
    baseline: dict[str, Any],
) -> tuple[bool, str]:
    """Return (ok, message)."""
    pinned = float(baseline["pinned_wer"])
    max_wer = float(baseline.get("max_wer", pinned + 0.02))
    max_delta = float(baseline.get("max_delta_wer", 0.015))
    delta = measured_wer - pinned
    if measured_wer > max_wer:
        return False, f"WER {measured_wer:.4f} > max_wer {max_wer:.4f} (pin {pinned:.4f})"
    if delta > max_delta:
        return False, (
            f"WER {measured_wer:.4f} regresses +{delta:.4f} vs pin {pinned:.4f} "
            f"(tol {max_delta:.4f})"
        )
    return True, f"WER {measured_wer:.4f} ok vs pin {pinned:.4f} (Δ {delta:+.4f})"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", type=Path, required=False)
    ap.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    ap.add_argument(
        "--allow-missing",
        action="store_true",
        help="Exit 0 when report missing (nightly best-effort)",
    )
    args = ap.parse_args()

    if not args.baseline.is_file():
        print(f"baseline missing: {args.baseline}", file=sys.stderr)
        return 1
    baseline = load_baseline(args.baseline)

    if args.report is None or not args.report.is_file():
        print("no --report; skip")
        return 0 if args.allow_missing else 1

    data = json.loads(args.report.read_text(encoding="utf-8"))
    measured = extract_wer(data)
    if measured is None:
        print("WER not found in report")
        return 0 if args.allow_missing else 1

    ok, message = check_regression(measured_wer=measured, baseline=baseline)
    print(message)
    if not ok:
        print(f"engine={baseline.get('engine')} model={baseline.get('model')}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
