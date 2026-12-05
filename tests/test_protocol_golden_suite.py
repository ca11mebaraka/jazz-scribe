"""Regression: synthetic protocol golden suite (extractive local judge)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.golden_score import (
    aggregate,
    list_golden_cases,
    load_expected,
    load_participants,
    load_transcript,
    score_protocol,
)
from jazz_scribe.llm.types import CompletionRequest, CompletionResult

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_golden_manifest_has_expected_breadth() -> None:
    cases = list_golden_cases(GOLDEN_ROOT)
    assert len(cases) >= 10
    names = {c.name for c in cases}
    for required in {
        "g01_standup",
        "g07_retro",
        "g09_incident",
        "g14_implicit_actions",
        "g15_asr_noise",
        "g16_two_hour",
    }:
        assert required in names
        assert (GOLDEN_ROOT / required / "notes.md").exists()


def test_extractive_golden_suite_meets_thresholds() -> None:
    """Published splits only — probe/burned are honest and excluded from floors."""
    builder = ProtocolBuilder(default_config(provider="none"))
    metrics = []
    for case_dir in list_golden_cases(GOLDEN_ROOT):
        expected = load_expected(case_dir)
        if expected.get("split") == "probe" or expected.get("burned_probe"):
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
    suite = aggregate(metrics)
    assert suite.format_ok_rate == 1.0
    assert suite.decision_recall >= 0.9
    assert suite.action_f1 >= 0.85
    assert (suite.owner_accuracy or 1.0) >= 0.85
    assert (suite.deadline_accuracy or 1.0) >= 0.85
    assert suite.hallucination_cases == 0


@pytest.mark.parametrize(
    "case_id",
    [
        "g01_standup",
        "g05_unclear_owners",
        "g12_slips",
        "g14_implicit_actions",
        "g15_asr_noise",
    ],
)
def test_extractive_key_cases_individually(case_id: str) -> None:
    case_dir = GOLDEN_ROOT / case_id
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    metrics = score_protocol(
        protocol,
        load_expected(case_dir),
        transcript_lines=load_transcript(case_dir),
        case_id=case_id,
    )
    assert metrics.format_ok
    assert metrics.action_f1 >= 0.85
    assert metrics.hallucination_hits == 0


def test_first_person_commitment_lever() -> None:
    lines = [
        "[t] Алиса: Я подготовлю changelog до пятницы.",
        "[t] Борис: Сделаю smoke до 12.12.",
    ]
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=[{"name": "Алиса"}, {"name": "Борис"}],
    )
    whats = " ".join(a.what for a in protocol.action_items).lower()
    assert "changelog" in whats
    assert "smoke" in whats
    assert protocol.action_items[0].owner == "Алиса"
    assert any(a.deadline for a in protocol.action_items)


def test_weekday_deadline_lever() -> None:
    lines = ["[t] Павел: Я возьму контракт API до среды."]
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=[{"name": "Павел"}],
    )
    assert protocol.action_items
    assert protocol.action_items[0].deadline
    assert "сред" in protocol.action_items[0].deadline.lower()


def test_implicit_assignee_lever() -> None:
    lines = ["[t] Илья: Пусть Вера проверит ссылки до завтра."]
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=[{"name": "Илья"}, {"name": "Вера"}],
    )
    assert protocol.action_items
    assert protocol.action_items[0].owner == "Вера"
    assert protocol.action_items[0].deadline


def test_dedupe_repeated_tail() -> None:
    case_dir = GOLDEN_ROOT / "g03_long_ru"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    whats = [a.what.lower() for a in protocol.action_items]
    # documentation appears twice in transcript but once in protocol
    assert sum("документац" in w for w in whats) == 1


def test_two_hour_extractive_latency_and_tail_coverage() -> None:
    case_dir = GOLDEN_ROOT / "g16_two_hour"
    lines = load_transcript(case_dir)
    assert len(lines) >= 60
    started = time.perf_counter()
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=load_participants(case_dir),
    )
    elapsed_ms = (time.perf_counter() - started) * 1000
    metrics = score_protocol(
        protocol,
        load_expected(case_dir),
        transcript_lines=lines,
        case_id="g16_two_hour",
    )
    assert metrics.action_f1 >= 0.85
    assert metrics.decision_recall >= 0.9
    assert elapsed_ms < 2000  # pure extractive should be near-instant
    assert protocol.meta.get("transcript_lines", 0) >= 60


def test_hierarchical_chunking_preserves_late_actions() -> None:
    """Fake LLM echoes a minimal protocol; builder must chunk long input."""

    class RecordingProvider:
        name = "openai_compatible"

        def __init__(self) -> None:
            self.calls = 0
            self.user_blobs: list[str] = []

        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            user = next(m.content for m in request.messages if m.role == "user")
            self.user_blobs.append(user)
            payload = {
                "schema_version": "1.0",
                "language": "ru",
                "topic": "длинная встреча",
                "participants": [{"name": "Алина"}],
                "summary": "чанки",
                "key_discussions": [],
                "decisions": [{"text": "утвердить архитектуру шлюза"}],
                "action_items": [
                    {
                        "what": "матрицу рисков к 18.12",
                        "owner": "Кира",
                        "deadline": "к 18.12",
                        "status": "open",
                    }
                ],
                "open_questions": ["хватит ли квоты"],
                "meta": {},
            }
            # Merge path: if partial protocols JSON present, return merged-like.
            if "partial" in user.lower() or "частичн" in user.lower() or "[{" in user:
                payload["meta"] = {"merged": True}
            return CompletionResult(
                content=json.dumps(payload, ensure_ascii=False),
                model="fake",
                provider=self.name,
            )

    case_dir = GOLDEN_ROOT / "g16_two_hour"
    lines = load_transcript(case_dir)
    provider = RecordingProvider()
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="http://127.0.0.1:9/v1",
        context_limit_chars=800,
        chunk_overlap_chars=120,
    )
    protocol = ProtocolBuilder(cfg, provider=provider).build(
        transcript_lines=lines,
        participants=load_participants(case_dir),
    )
    assert provider.calls >= 2  # chunk + merge (or multiple chunks)
    assert protocol.action_items
    assert any("18.12" in (a.deadline or a.what) for a in protocol.action_items)
    # Late-meeting content must appear in at least one chunk blob.
    assert any("матриц" in blob.lower() or "квот" in blob.lower() for blob in provider.user_blobs)


def test_no_decisions_case_does_not_hallucinate() -> None:
    case_dir = GOLDEN_ROOT / "g04_no_decisions"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    assert protocol.decisions == []
    assert protocol.action_items == []
