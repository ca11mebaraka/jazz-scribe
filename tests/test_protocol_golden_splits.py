"""Round-2: hard/held-out splits must stay separated in metrics."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.golden_score import (
    list_golden_cases,
    load_expected,
    load_participants,
    load_transcript,
    run_extractive_suite,
    score_protocol,
)

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_declares_dev_and_heldout() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 2
    assert len(manifest["splits"]["dev"]) >= 16
    assert len(manifest["splits"]["heldout"]) >= 16
    assert "Do not tune" in manifest["policy"]["heldout"]


def test_heldout_cases_marked() -> None:
    heldout = []
    for case_dir in list_golden_cases(GOLDEN_ROOT):
        expected = load_expected(case_dir)
        if expected.get("split") == "heldout":
            heldout.append(case_dir.name)
            assert case_dir.name.startswith("ho")
            assert expected.get("difficulty") == "hard"
    assert len(heldout) >= 4


def test_suite_reports_by_split() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    assert "dev" in suite.by_split
    assert "heldout" in suite.by_split
    assert "dev_hard" in suite.by_split
    # Easy smoke stays strong.
    assert suite.by_split["dev_easy"]["action_f1"] >= 0.9
    assert suite.by_split["dev_easy"]["decision_recall"] >= 0.9
    # Hard-dev improved but need not be perfect 1.0.
    assert suite.by_split["dev_hard"]["action_f1"] >= 0.75
    assert suite.by_split["dev_hard"]["decision_recall"] >= 0.75
    assert suite.by_split["dev_hard"]["hallucination_cases"] == 0
    # Held-out is reported separately; floor, not 1.0 target.
    assert suite.by_split["heldout"]["action_f1"] >= 0.7
    assert suite.by_split["heldout"]["decision_recall"] >= 0.7
    assert suite.by_split["heldout"]["hallucination_cases"] == 0


def test_negative_tempting_language_no_structured_items() -> None:
    case_dir = GOLDEN_ROOT / "h08_neg_tempting_language"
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
    assert protocol.decisions == []
    assert protocol.action_items == []
    assert metrics.hallucination_hits == 0


def test_retract_keeps_final_decision_only() -> None:
    case_dir = GOLDEN_ROOT / "h03_decision_retract"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    blob = " ".join(d.text for d in protocol.decisions).lower()
    assert "сред" in blob
    assert "понедельник" not in blob


def test_multi_owner_and_relative_deadline() -> None:
    case_dir = GOLDEN_ROOT / "h05_multi_owners"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    owners = " ".join(a.owner or "" for a in protocol.action_items)
    assert "Рома" in owners and "Света" in owners
    assert any(a.deadline for a in protocol.action_items)
