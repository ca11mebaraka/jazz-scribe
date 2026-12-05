"""Categorize protocol extraction misses and measure one lever at a time."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe.llm.golden_score import (
    CaseMetrics,
    default_golden_dir,
    list_golden_cases,
    load_expected,
    load_participants,
    load_transcript,
    run_extractive_suite,
    score_protocol,
)

ErrorType = str

ERROR_TYPES = (
    "missed_decision",
    "false_action",
    "wrong_owner_or_deadline",
    "glued_themes",
    "hallucination",
    "asr_content_loss",
    "other",
)


@dataclass
class ErrorInstance:
    case_id: str
    split: str
    error_type: ErrorType
    detail: str = ""


@dataclass
class TaxonomyReport:
    counts: dict[str, int]
    instances: list[ErrorInstance] = field(default_factory=list)
    by_split: dict[str, dict[str, int]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "counts": self.counts,
            "by_split": self.by_split,
            "instances": [asdict(i) for i in self.instances],
        }


@dataclass
class LeverResult:
    name: str
    error_type: ErrorType
    split: str
    before: dict[str, Any]
    after: dict[str, Any]
    delta_action_f1: float
    delta_decision_recall: float
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_case(metrics: CaseMetrics, expected: dict[str, Any]) -> list[ErrorInstance]:
    """Map case-level score gaps into taxonomy buckets."""
    out: list[ErrorInstance] = []
    split = metrics.split
    cid = metrics.case_id

    if metrics.missing_decisions:
        out.append(
            ErrorInstance(
                cid,
                split,
                "missed_decision",
                detail=f"missing_indices={metrics.missing_decisions}",
            )
        )
    if metrics.action_precision < 0.999 and metrics.action_recall >= 0.999:
        # Extra predicted actions (or unmatched predicted).
        style = str(expected.get("style") or "")
        et: ErrorType = "asr_content_loss" if "asr" in style else "false_action"
        out.append(
            ErrorInstance(
                cid,
                split,
                et,
                detail=f"precision={metrics.action_precision:.3f}",
            )
        )
    elif metrics.missing_actions:
        out.append(
            ErrorInstance(
                cid,
                split,
                "false_action"
                if metrics.action_precision < 0.999
                else "missed_decision",
                detail=f"missing_actions={metrics.missing_actions}",
            )
        )
        # Missing action content is closer to missed commitment than decision;
        # re-tag when recall is the only gap.
        if metrics.action_recall < 0.999 and metrics.action_precision >= 0.999:
            out[-1] = ErrorInstance(
                cid,
                split,
                "missed_decision",
                detail=f"missing_actions={metrics.missing_actions}",
            )

    own = metrics.owner_accuracy
    dl = metrics.deadline_accuracy
    if (own is not None and own < 0.999) or (dl is not None and dl < 0.999):
        out.append(
            ErrorInstance(
                cid,
                split,
                "wrong_owner_or_deadline",
                detail=f"owner={own} deadline={dl}",
            )
        )

    if expected.get("long_meeting") or expected.get("style") in {
        "long_2h_themes",
        "long",
    }:
        if not metrics.topic_ok or "theme" in " ".join(metrics.notes).lower():
            out.append(
                ErrorInstance(cid, split, "glued_themes", detail="topic/theme gap")
            )

    if metrics.hallucination_hits:
        out.append(
            ErrorInstance(
                cid,
                split,
                "hallucination",
                detail=",".join(metrics.forbidden_hits),
            )
        )

    if not out and (
        metrics.action_f1 < 0.999
        or metrics.decision_recall < 0.999
        or not metrics.topic_ok
        or metrics.notes
    ):
        out.append(
            ErrorInstance(
                cid,
                split,
                "other",
                detail=f"f1={metrics.action_f1:.3f} topic={metrics.topic_ok} notes={metrics.notes}",
            )
        )
    return out


def build_taxonomy(*, golden_dir: Path | None = None) -> TaxonomyReport:
    suite = run_extractive_suite(golden_dir=golden_dir)
    root = golden_dir or default_golden_dir()
    expected_by_id = {
        case_dir.name: load_expected(case_dir) for case_dir in list_golden_cases(root)
    }
    instances: list[ErrorInstance] = []
    for case in suite.cases:
        instances.extend(classify_case(case, expected_by_id.get(case.case_id, {})))

    counts = Counter(i.error_type for i in instances)
    by_split: dict[str, dict[str, int]] = {}
    for i in instances:
        by_split.setdefault(i.split, Counter())[i.error_type] += 1
    by_split_plain = {k: dict(v) for k, v in by_split.items()}
    return TaxonomyReport(
        counts={t: int(counts.get(t, 0)) for t in ERROR_TYPES},
        instances=instances,
        by_split=by_split_plain,
    )


def _score_split(split: str, *, golden_dir: Path | None = None) -> dict[str, Any]:
    from jazz_scribe.llm import ProtocolBuilder, default_config

    root = golden_dir or default_golden_dir()
    builder = ProtocolBuilder(default_config(provider="none"))
    metrics: list[CaseMetrics] = []
    for case_dir in list_golden_cases(root):
        expected = load_expected(case_dir)
        case_split = str(expected.get("split") or "dev")
        difficulty = str(expected.get("difficulty") or "easy")
        if split == "dev_hard":
            if case_split != "dev" or difficulty != "hard":
                continue
        elif case_split != split:
            continue
        protocol = builder.build(
            transcript_lines=load_transcript(case_dir),
            participants=load_participants(case_dir),
        )
        metrics.append(
            score_protocol(
                protocol,
                expected,
                transcript_lines=load_transcript(case_dir),
                case_id=case_dir.name,
            )
        )
    n = max(1, len(metrics))
    return {
        "case_count": len(metrics),
        "decision_recall": sum(m.decision_recall for m in metrics) / n,
        "action_f1": sum(m.action_f1 for m in metrics) / n,
        "hallucination_cases": sum(1 for m in metrics if m.hallucination_hits > 0),
    }


def measure_lever_on_cases(
    *,
    name: str,
    error_type: ErrorType,
    case_ids: list[str],
    mutate: Callable[[], None] | None,
    restore: Callable[[], None] | None,
    golden_dir: Path | None = None,
) -> LeverResult:
    """Measure before/after on specific hard-dev cases.

    ``mutate``/``restore`` are optional hooks for monkeypatch-style experiments.
    For committed levers, call once after the code change and compare to a saved baseline.
    """
    from jazz_scribe.llm import ProtocolBuilder, default_config

    root = golden_dir or default_golden_dir()

    def _run() -> dict[str, Any]:
        builder = ProtocolBuilder(default_config(provider="none"))
        metrics: list[CaseMetrics] = []
        for cid in case_ids:
            case_dir = root / cid
            protocol = builder.build(
                transcript_lines=load_transcript(case_dir),
                participants=load_participants(case_dir),
            )
            metrics.append(
                score_protocol(
                    protocol,
                    load_expected(case_dir),
                    transcript_lines=load_transcript(case_dir),
                    case_id=cid,
                )
            )
        n = max(1, len(metrics))
        return {
            "case_count": len(metrics),
            "decision_recall": sum(m.decision_recall for m in metrics) / n,
            "action_f1": sum(m.action_f1 for m in metrics) / n,
            "cases": {m.case_id: m.action_f1 for m in metrics},
        }

    before = _run()
    if mutate is not None:
        mutate()
    after = _run() if mutate is not None else before
    if restore is not None:
        restore()
    return LeverResult(
        name=name,
        error_type=error_type,
        split="dev_hard",
        before=before,
        after=after,
        delta_action_f1=float(after["action_f1"]) - float(before["action_f1"]),
        delta_decision_recall=float(after["decision_recall"])
        - float(before["decision_recall"]),
    )


def score_hard_dev_snapshot(*, golden_dir: Path | None = None) -> dict[str, Any]:
    return _score_split("dev_hard", golden_dir=golden_dir)


def dump_taxonomy_json(path: Path, *, golden_dir: Path | None = None) -> dict[str, Any]:
    report = build_taxonomy(golden_dir=golden_dir)
    payload = report.to_dict()
    payload["hard_dev"] = score_hard_dev_snapshot(golden_dir=golden_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    payload = dump_taxonomy_json(
        Path("docs/verification/protocol-error-taxonomy-2026-12-06.json")
    )
    print(json.dumps({k: payload[k] for k in ("counts", "by_split", "hard_dev")}, indent=2))


if __name__ == "__main__":
    main()
