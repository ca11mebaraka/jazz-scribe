#!/usr/bin/env python3
"""Score extractive protocol on selected cases; print aggregate metrics."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jazz_scribe.llm.golden_score import (  # noqa: E402
    list_golden_cases,
    load_expected,
    load_participants,
    load_transcript,
    score_protocol,
    aggregate,
)
from jazz_scribe.llm.extractive import build_extractive_protocol  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--golden", type=Path, default=ROOT / "testdata" / "protocol" / "golden")
    p.add_argument(
        "--prefix",
        default="n5",
        help="Only cases whose directory name starts with this prefix",
    )
    p.add_argument("--label", default="")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    cases_metrics = []
    for case_dir in list_golden_cases(args.golden):
        if not case_dir.name.startswith(args.prefix):
            continue
        expected = load_expected(case_dir)
        protocol = build_extractive_protocol(
            transcript_lines=load_transcript(case_dir),
            participants=load_participants(case_dir),
        )
        cases_metrics.append(score_protocol(protocol, expected=expected, case_id=case_dir.name))

    suite = aggregate(cases_metrics)
    # Prefer by_split.probe if present else overall
    probe = (suite.by_split or {}).get("probe") or {}
    row = {
        "label": args.label,
        "prefix": args.prefix,
        "case_count": len(cases_metrics),
        "action_f1": probe.get("action_f1", suite.action_f1),
        "deadline_accuracy": probe.get("deadline_accuracy", suite.deadline_accuracy),
        "decision_recall": probe.get("decision_recall", suite.decision_recall),
        "owner_accuracy": probe.get("owner_accuracy", suite.owner_accuracy),
        "format_ok_rate": probe.get("format_ok_rate", suite.format_ok_rate),
        "per_case": [
            {
                "id": c.case_id,
                "action_f1": c.action_f1,
                "deadline_accuracy": c.deadline_accuracy,
                "decision_recall": c.decision_recall,
                "owner_accuracy": c.owner_accuracy,
                "missing_actions": c.missing_actions,
                "notes": c.notes,
            }
            for c in cases_metrics
        ],
    }
    print(json.dumps(row, ensure_ascii=False, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
