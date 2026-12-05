"""Baseline comparison between selftest report versions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_report(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def compare_reports(
    current: dict[str, Any],
    baseline: dict[str, Any],
    *,
    wer_regress_tol: float = 0.05,
) -> dict[str, Any]:
    """Compare key metrics; flag regressions beyond tolerance."""
    cur_m = dict(current.get("metrics") or {})
    base_m = dict(baseline.get("metrics") or {})
    deltas = {
        "wer": float(cur_m.get("wer", 0)) - float(base_m.get("wer", 0)),
        "cer": float(cur_m.get("cer", 0)) - float(base_m.get("cer", 0)),
        "attribution_accuracy": float(cur_m.get("attribution_accuracy", 0))
        - float(base_m.get("attribution_accuracy", 0)),
    }
    regressions: list[str] = []
    if deltas["wer"] > wer_regress_tol:
        regressions.append(f"wer +{deltas['wer']:.4f} > tol {wer_regress_tol}")
    if deltas["cer"] > wer_regress_tol:
        regressions.append(f"cer +{deltas['cer']:.4f} > tol {wer_regress_tol}")
    if deltas["attribution_accuracy"] < -wer_regress_tol:
        regressions.append(
            f"attribution_accuracy {deltas['attribution_accuracy']:.4f} < -tol"
        )
    return {
        "baseline_corpus": baseline.get("corpus"),
        "baseline_asr_profile": baseline.get("asr_profile"),
        "deltas": deltas,
        "regressions": regressions,
        "ok": not regressions,
    }
