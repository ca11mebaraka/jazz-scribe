"""Round-5: deadline/owner generalization, cancel/status, suite floors."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.deadlines import find_deadline_span, resolve_deadline
from jazz_scribe.llm.golden_score import (
    load_expected,
    load_participants,
    load_transcript,
    run_extractive_suite,
    score_protocol,
)
from jazz_scribe.llm.suite_metrics import (
    DEFAULT_FLOORS,
    build_summary_table,
    check_floors,
)

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_v5() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 5
    assert any(x.startswith("h15") for x in manifest["splits"]["dev"])


def test_deadline_general_patterns_moscow() -> None:
    anchor = date(2026, 12, 6)  # Sunday
    assert resolve_deadline("к концу дня", anchor=anchor) == "2026-12-06"
    assert resolve_deadline("by end of month", anchor=anchor) == "2026-12-31"
    assert resolve_deadline("by the twelfth", anchor=anchor) == "2026-12-12"
    assert resolve_deadline("by 09:00", anchor=anchor) == "09:00"
    assert (
        resolve_deadline("на следующей неделе в понедельник", anchor=anchor)
        == "2026-12-07"
    )
    assert (
        resolve_deadline("в понедельник на следующей неделе", anchor=anchor)
        == "2026-12-07"
    )
    assert resolve_deadline("после релиза", anchor=anchor) == "after:релиза"
    assert resolve_deadline("с 10.12 по 15.12", anchor=anchor) == "2026-12-15"
    assert find_deadline_span("сделаю выгрузку с 10.12 по 15.12")


def test_validation_deadline_floor_after_generalization() -> None:
    """Former probe (pp*) is validation after round-6 role remap; keep r5 floors."""
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    # Prefer new role names; fall back if remap not applied yet.
    val = suite.by_split.get("validation") or suite.by_split.get("probe")
    test = suite.by_split.get("test") or suite.by_split.get("heldout")
    assert val is not None and test is not None
    # validation = former pp* (tuned in r5) — still high
    if "validation" in suite.by_split:
        assert val["deadline_accuracy"] >= 0.85
        assert val["action_f1"] >= 0.85
    assert test["deadline_accuracy"] >= 0.85
    assert test["action_f1"] >= 0.85


def test_owner_patterns_hard_dev() -> None:
    case_dir = GOLDEN_ROOT / "h16_owner_patterns"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    metrics = score_protocol(
        protocol,
        load_expected(case_dir),
        transcript_lines=load_transcript(case_dir),
        case_id=case_dir.name,
    )
    assert metrics.action_f1 == 1.0
    assert metrics.owner_accuracy == 1.0
    owners = " ".join(a.owner or "" for a in protocol.action_items)
    assert "Иван" in owners and "Маша" in owners and "Петя" in owners
    assert any(a.owner is None for a in protocol.action_items)


def test_action_cancel_and_status() -> None:
    case_dir = GOLDEN_ROOT / "h17_action_cancel_status"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    whats = " ".join(a.what for a in protocol.action_items).lower()
    assert "миграц" not in whats
    assert any(a.status == "done" for a in protocol.action_items)
    metrics = score_protocol(
        protocol,
        load_expected(case_dir),
        transcript_lines=load_transcript(case_dir),
        case_id=case_dir.name,
    )
    assert metrics.hallucination_hits == 0


def test_suite_metrics_floors_ci_gate() -> None:
    summary = build_summary_table()
    results = check_floors(summary, floors=DEFAULT_FLOORS)
    failed = [r for r in results if not r.ok]
    assert not failed, failed
    # Table must include role cuts (round-6 names; heldout legacy optional).
    for key in ("dev_easy", "dev_hard", "validation", "adversarial"):
        assert key in summary["by_split"]
    assert "test" in summary["by_split"] or "heldout" in summary["by_split"]
