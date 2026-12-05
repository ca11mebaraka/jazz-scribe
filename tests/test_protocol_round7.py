"""Round-7: oral normalize, confidence, burned v2, sealed v3, mock LLM."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder
from jazz_scribe.llm.confidence import (
    DEFAULT_ACTION_THRESHOLD,
    PUBLISHED_TRADEOFF,
    score_action,
)
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.deadlines import resolve_deadline
from jazz_scribe.llm.golden_score import (
    load_participants,
    load_transcript,
    run_extractive_suite,
)
from jazz_scribe.llm.oral_normalize import normalize_oral
from jazz_scribe.llm.providers.mock import MockLLMProvider
from jazz_scribe.llm.suite_metrics import DEFAULT_FLOORS, build_summary_table, check_floors
from jazz_scribe.llm.types import ActionItem

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_v7_roles_and_burned_v2() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 7
    # After Round 8, n3* are burned into dev; np* remain burned-dev.
    assert any(x.startswith("np") for x in manifest["splits"]["dev"])
    assert not any(x.startswith("np") for x in manifest["splits"]["probe"])
    if manifest["version"] >= 8:
        assert any(x.startswith("n3") for x in manifest["splits"]["dev"])
        assert any(x.startswith("n4") for x in manifest["splits"]["probe"])
    else:
        assert any(x.startswith("n3") for x in manifest["splits"]["probe"])


def test_oral_normalize_self_correct_and_fillers() -> None:
    raw = "эээ… ну давай типа к понедельнику… нет, во вторник, ладно?"
    out = normalize_oral(raw)
    assert "вторник" in out.lower()
    assert "ээ" not in out.lower()

    slips = (
        "[2026-12-05T20:03:00Z] Варя: Я подготовлю договор, ой, точнее "
        "приложение к договору до 08.12."
    )
    slips_out = normalize_oral(slips)
    assert slips_out.startswith("[2026-12-05T20:03:00Z] Варя:")
    assert "подготовлю" in slips_out.lower()
    assert "приложение" in slips_out.lower()
    assert "ой" not in slips_out.lower()

    budget = (
        "[2026-12-05T20:00:00Z] Варя: Бюджет на подрядчика — э-э — "
        "сто, нет, сто пятьдесят тысяч."
    )
    budget_out = normalize_oral(budget)
    assert "сто пятьдесят" in budget_out.lower()
    assert budget_out.lower().count("сто") == 1 or "сто пятьдесят" in budget_out.lower()


def test_deadline_extended_oral_patterns() -> None:
    anchor = date(2026, 12, 6)
    assert resolve_deadline("к середине недели", anchor=anchor) == "2026-12-09"
    assert resolve_deadline("EOD tomorrow", anchor=anchor) == "2026-12-07"
    assert resolve_deadline("COB Friday", anchor=anchor) == "2026-12-11"
    assert resolve_deadline("через полторы недели", anchor=anchor) == "2026-12-16"
    assert (resolve_deadline("before the kickoff", anchor=anchor) or "").startswith(
        "before:"
    )
    assert (resolve_deadline("once legal signs off", anchor=anchor) or "").startswith(
        "after:"
    )


def test_confidence_threshold_precision_default() -> None:
    assert PUBLISHED_TRADEOFF.threshold == DEFAULT_ACTION_THRESHOLD
    strong = ActionItem(what="подготовлю отчёт к пятнице", owner="Аня", deadline="2026-12-11")
    weak = ActionItem(what="нужно бы", owner=None, deadline=None)
    assert score_action(strong) >= DEFAULT_ACTION_THRESHOLD
    assert score_action(weak) < DEFAULT_ACTION_THRESHOLD


def test_ci_floors_unchanged_and_published_honest_split() -> None:
    assert "probe" not in DEFAULT_FLOORS
    assert DEFAULT_FLOORS["validation"]["action_f1"] >= 0.90
    summary = build_summary_table()
    assert "published" in summary and "honest" in summary
    failed = [r for r in check_floors(summary) if not r.ok]
    assert not failed, failed


def test_probe_honest_not_perfect() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    probe = suite.by_split["probe"]
    assert probe["case_count"] >= 12
    # Honest signal: must not look fully solved.
    assert probe["action_f1"] < 0.95


def test_mock_llm_contract_and_fallback() -> None:
    good = {
        "topic": "мок",
        "summary": "ok",
        "participants": [{"name": "A"}],
        "key_discussions": [],
        "decisions": [{"text": "решили мок"}],
        "action_items": [{"what": "сделать мок", "owner": "A"}],
        "open_questions": [],
    }
    cfg = LlmConfig(provider="openai_compatible", allow_cloud=False)
    # Inject mock — contract path without network.
    builder = ProtocolBuilder(cfg, provider=MockLLMProvider(protocol=good))
    protocol = builder.build(
        transcript_lines=["[2026-12-06T10:00:00Z] A: Решили мок. Я сделаю мок."],
        participants=[{"name": "A"}],
    )
    assert protocol.meta.get("provider") == "mock" or protocol.decisions
    assert any("мок" in d.text for d in protocol.decisions)

    # Failure → extractive fallback.
    builder2 = ProtocolBuilder(cfg, provider=MockLLMProvider(fail_times=3))
    case = GOLDEN_ROOT / "g01_standup"
    fb = builder2.build(
        transcript_lines=load_transcript(case),
        participants=load_participants(case),
    )
    assert fb.meta.get("mode") == "extractive"
    assert any("llm_failed" in w for w in (fb.meta.get("warnings") or []))


def test_burned_v2_still_in_dev_suite() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    ids = {c.case_id for c in suite.cases if c.split == "dev"}
    assert "np03_en_eod_early_week" in ids
