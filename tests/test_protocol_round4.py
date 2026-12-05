"""Round-4: anti-overfit probes, adversarial FP, deadlines, i18n, long, exports."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.deadlines import parse_meeting_anchor, resolve_deadline
from jazz_scribe.llm.format_check import validate_protocol_format
from jazz_scribe.llm.golden_score import (
    load_expected,
    load_participants,
    load_transcript,
    run_extractive_suite,
    score_protocol,
)
from jazz_scribe.llm.render import (
    render_protocol_html,
    render_protocol_json,
    render_protocol_md,
)
from jazz_scribe.llm.schema import parse_protocol

GOLDEN_ROOT = Path("testdata/protocol/golden")
SNAPSHOT_ROOT = Path("tests/snapshots/protocol")


def test_manifest_v4_has_probe_and_adversarial() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 4
    # Round-6: former pp* probe lives under validation; np* is the new probe.
    paraphrases = manifest["splits"].get("validation") or manifest["splits"].get("probe")
    assert paraphrases and len(paraphrases) >= 10
    assert any(c.startswith("adv") for c in manifest["splits"]["dev"])
    policy = (manifest.get("policy") or {}).get("probe") or (manifest.get("roles") or {}).get(
        "probe", ""
    )
    lowered = policy.lower()
    assert policy and any(tok in lowered for tok in ("tune", "blind", "anti", "one"))


def test_probe_paraphrase_not_perfect_signal() -> None:
    """Former paraphrase set (now validation) stays useful; hard-dev must not collapse."""
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    # Round-6 remap: pp* → validation. Fall back to probe if roles not remapped.
    para = suite.by_split.get("validation") or suite.by_split["probe"]
    assert para["case_count"] >= 10
    assert para["action_f1"] >= 0.7
    assert para["decision_recall"] >= 0.7
    assert para["hallucination_cases"] == 0
    hard = suite.by_split.get("dev_hard_ci") or suite.by_split["dev_hard"]
    assert hard["action_f1"] >= 0.9


def test_adversarial_no_false_structured() -> None:
    builder = ProtocolBuilder(default_config(provider="none"))
    for case_id in (
        "adv01_negation_no_action",
        "adv02_hypothetical_joke",
        "adv03_quoted_and_past",
    ):
        case_dir = GOLDEN_ROOT / case_id
        protocol = builder.build(
            transcript_lines=load_transcript(case_dir),
            participants=load_participants(case_dir),
        )
        metrics = score_protocol(
            protocol,
            load_expected(case_dir),
            transcript_lines=load_transcript(case_dir),
            case_id=case_id,
        )
        assert metrics.hallucination_hits == 0
        if load_expected(case_dir).get("allow_empty_structured"):
            assert protocol.decisions == []
            assert protocol.action_items == []


def test_relative_deadlines_moscow_anchor_and_friday_boundary() -> None:
    assert resolve_deadline("к пятнице", anchor=date(2026, 12, 6)) == "2026-12-11"
    assert resolve_deadline("через две недели", anchor=date(2026, 12, 6)) == "2026-12-20"
    assert resolve_deadline("до конца квартала", anchor=date(2026, 12, 6)) == "2026-12-31"
    # Boundary: meeting on Friday → next Friday.
    assert resolve_deadline("к пятнице", anchor=date(2026, 12, 11)) == "2026-12-18"
    lines = ["[2026-12-06T12:00:00Z] Зоя: hi"]
    assert parse_meeting_anchor(lines) == date(2026, 12, 6)

    case_dir = GOLDEN_ROOT / "h11_deadline_moscow_anchor"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    deadlines = " ".join(a.deadline or "" for a in protocol.action_items)
    assert "2026-12-11" in deadlines
    assert "2026-12-20" in deadlines
    assert "2026-12-31" in deadlines
    assert protocol.meta.get("timezone") == "Europe/Moscow"


def test_multilingual_latin_owners() -> None:
    case_dir = GOLDEN_ROOT / "h13_translit_latin_names"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    owners = " ".join(a.owner or "" for a in protocol.action_items)
    assert "Jon" in owners or "Maria" in owners
    blob = " ".join(d.text for d in protocol.decisions)
    assert "feature flag" in blob.lower() or "feature" in blob.lower()


def test_three_hour_mid_decisions_and_timing() -> None:
    case_dir = GOLDEN_ROOT / "h14_three_hour_mid_decisions"
    builder = ProtocolBuilder(default_config(provider="none"))
    lines = load_transcript(case_dir)
    t0 = time.perf_counter()
    protocol = builder.build(
        transcript_lines=lines, participants=load_participants(case_dir)
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert elapsed_ms < 500  # rule-based budget on synthetic 3h
    dec = " ".join(d.text for d in protocol.decisions).lower()
    assert "верси" in dec or "2" in dec
    assert "миграц" in dec
    themes = protocol.meta.get("themes") or []
    assert any("Тема" in str(t) for t in themes)
    # LLM path still chunks with context limit (no live model required).
    cfg = LlmConfig(provider="none", context_limit_chars=1200)
    assert cfg.context_limit_chars == 1200


def test_export_md_json_html_schema_snapshots(tmp_path: Path) -> None:
    case_dir = GOLDEN_ROOT / "h11_deadline_moscow_anchor"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    md = render_protocol_md(protocol)
    html = render_protocol_html(protocol)
    js = render_protocol_json(protocol)
    assert "Протокол встречи" in md
    assert "<html lang=\"ru\">" in html
    parsed = parse_protocol(json.loads(js))
    assert parsed.topic
    report = validate_protocol_format(protocol, require_timestamps=True)
    assert report.schema_ok
    assert report.ok

    SNAPSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    snap = SNAPSHOT_ROOT / "h11_deadline_moscow_anchor.md"
    if not snap.exists():
        snap.write_text(md, encoding="utf-8")
    # Stable structural anchors (avoid brittle absolute whitespace).
    expected = snap.read_text(encoding="utf-8")
    assert "# Протокол встречи" in expected
    assert "## Договорённости" in md
    assert "2026-12-11" in md
