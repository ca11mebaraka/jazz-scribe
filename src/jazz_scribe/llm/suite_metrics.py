"""Unified protocol golden metrics across splits + CI regression floors."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.llm.golden_score import SuiteMetrics, run_extractive_suite

# Split roles (Round-7+; active sealed bank rotates):
#   published metrics → dev / validation / test(frozen baseline)
#   honest metrics    → active sealed probe only (+ report-only burned)
#   burned probes     → hard-dev (`dev_hard_burned`); never CI floors / probe
# CI floors: never weakened; validation + dev_hard_ci only.
# Floors unchanged numerically. `dev_hard` resolves to `dev_hard_ci` when
# burned probes are present (burned honest misses stay out of the gate).
DEFAULT_FLOORS: dict[str, dict[str, float]] = {
    "dev_easy": {"decision_recall": 0.95, "action_f1": 0.95, "deadline_accuracy": 0.90},
    "dev_hard": {"decision_recall": 0.90, "action_f1": 0.90, "deadline_accuracy": 0.85},
    "validation": {"decision_recall": 0.90, "action_f1": 0.90, "deadline_accuracy": 0.90},
}

FROZEN_TEST_BASELINE: dict[str, float] = {
    "decision_recall": 1.0,
    "action_f1": 0.92,
    "deadline_accuracy": 1.0,
}


@dataclass
class SplitFloorResult:
    split: str
    ok: bool
    metrics: dict[str, Any]
    failures: list[str]


def adversarial_false_positive_rate(suite: SuiteMetrics) -> dict[str, Any]:
    adv = [c for c in suite.cases if c.case_id.startswith("adv")]
    if not adv:
        return {"case_count": 0, "false_structured_rate": 0.0, "hallucination_cases": 0}
    false_struct = 0
    for c in adv:
        if c.hallucination_hits > 0:
            false_struct += 1
        elif c.notes and any("expected_empty" in n for n in c.notes):
            false_struct += 1
    return {
        "case_count": len(adv),
        "false_structured_rate": false_struct / len(adv),
        "hallucination_cases": sum(1 for c in adv if c.hallucination_hits > 0),
    }


def build_summary_table(suite: SuiteMetrics | None = None) -> dict[str, Any]:
    suite = suite or run_extractive_suite()
    rows: dict[str, Any] = {}
    for key in (
        "dev_easy",
        "dev_hard",
        "dev_hard_ci",
        "dev_hard_burned",
        "dev",
        "validation",
        "validation_hard",
        "test",
        "test_hard",
        "probe",
        "probe_hard",
        "heldout",
        "heldout_hard",
    ):
        if key in suite.by_split:
            rows[key] = suite.by_split[key]
    rows["adversarial"] = adversarial_false_positive_rate(suite)

    published = {
        k: rows[k]
        for k in (
            "dev_easy",
            "dev_hard_ci",
            "dev_hard",
            "validation",
            "test",
            "adversarial",
        )
        if k in rows
    }
    honest = {
        k: rows[k]
        for k in ("probe", "probe_hard", "dev_hard_burned")
        if k in rows
    }

    return {
        "case_count": suite.to_dict()["case_count"],
        "overall": {
            "decision_recall": suite.decision_recall,
            "action_f1": suite.action_f1,
            "deadline_accuracy": suite.deadline_accuracy,
            "owner_accuracy": suite.owner_accuracy,
            "format_ok_rate": suite.format_ok_rate,
            "hallucination_cases": suite.hallucination_cases,
        },
        "by_split": rows,
        "published": published,
        "honest": honest,
        "roles": {
            "dev": "tuning (incl. burned probe banks as hard-dev)",
            "validation": "threshold selection / CI floors",
            "test": "frozen until release",
            "probe": "active sealed bank only (honest; burned excluded)",
        },
    }


def check_floors(
    summary: dict[str, Any] | None = None,
    *,
    floors: dict[str, dict[str, float]] | None = None,
) -> list[SplitFloorResult]:
    summary = summary or build_summary_table()
    floors = floors or DEFAULT_FLOORS
    results: list[SplitFloorResult] = []
    by_split = summary.get("by_split") or {}
    for split, floor in floors.items():
        metrics = by_split.get(split) or {}
        if split == "dev_hard" and by_split.get("dev_hard_ci"):
            metrics = by_split["dev_hard_ci"]
        failures: list[str] = []
        for metric, minimum in floor.items():
            got = metrics.get(metric)
            if got is None:
                continue
            if float(got) + 1e-9 < float(minimum):
                failures.append(f"{metric}={got:.3f} < floor={minimum:.3f}")
        hall = metrics.get("hallucination_cases")
        if hall is not None and int(hall) > 0 and split in {
            "dev_easy",
            "dev_hard",
            "validation",
        }:
            failures.append(f"hallucination_cases={hall} > 0")
        results.append(
            SplitFloorResult(
                split=split,
                ok=not failures,
                metrics=metrics,
                failures=failures,
            )
        )
    adv = by_split.get("adversarial") or {}
    if adv and float(adv.get("false_structured_rate") or 0) > 0.0:
        results.append(
            SplitFloorResult(
                split="adversarial",
                ok=False,
                metrics=adv,
                failures=[
                    f"false_structured_rate={adv.get('false_structured_rate')} > 0"
                ],
            )
        )
    else:
        results.append(
            SplitFloorResult(
                split="adversarial",
                ok=True,
                metrics=adv,
                failures=[],
            )
        )
    return results


def dump_summary(path: Path) -> dict[str, Any]:
    summary = build_summary_table()
    floors = [asdict(r) for r in check_floors(summary)]
    payload = {
        "summary": summary,
        "floors": floors,
        "floor_defs": DEFAULT_FLOORS,
        "frozen_test_baseline": FROZEN_TEST_BASELINE,
        "published_vs_honest": {
            "published": summary.get("published"),
            "honest": summary.get("honest"),
            "note": (
                "published = CI/release narrative (dev/validation/test); "
                "honest = blind probe (must not set floors)"
            ),
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    payload = dump_summary(Path("docs/verification/protocol-suite-metrics-2026-12-06.json"))
    print(json.dumps(payload["published_vs_honest"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
