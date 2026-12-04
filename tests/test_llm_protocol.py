from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers import build_provider
from jazz_scribe.llm.types import CompletionRequest, CompletionResult
from jazz_scribe.meeting_store import MeetingStore


class FakeProvider:
    name = "openai_compatible"

    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        assert request.messages[0].role == "system"
        return CompletionResult(
            content=json.dumps(self.payload, ensure_ascii=False),
            model="fake",
            provider=self.name,
        )


def _sample_protocol_dict() -> dict:
    return {
        "schema_version": "1.0",
        "language": "ru",
        "topic": "Планирование релиза",
        "participants": [{"name": "Алиса"}, {"name": "Боб"}],
        "summary": "Обсудили сроки и задачи.",
        "key_discussions": [{"title": "Сроки", "points": ["Релиз на следующей неделе"]}],
        "decisions": [{"text": "Решили выпустить в пятницу", "decided_by": "Алиса"}],
        "action_items": [
            {"what": "подготовить чеклист", "owner": "Боб", "deadline": "пятница", "status": "open"}
        ],
        "open_questions": ["Нужен ли hotfix?"],
        "meta": {},
    }


def test_default_is_none_local_first() -> None:
    cfg = default_config()
    assert cfg.provider == "none"
    assert cfg.allow_cloud is False


def test_remote_openai_requires_allow_cloud() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="https://api.example.com/v1",
    )
    with pytest.raises(ValueError, match="allow_cloud"):
        cfg.validate()


def test_gigachat_requires_allow_cloud() -> None:
    cfg = LlmConfig(provider="gigachat", allow_cloud=False)
    with pytest.raises(ValueError, match="allow_cloud"):
        build_provider(cfg)


def test_extractive_none_provider(tmp_path: Path) -> None:
    lines = [
        "[t] Алиса: Привет, обсудим сроки",
        "[t] Боб: Решили выпустить в пятницу",
        "[t] Боб: Возьму задачу на себя до пятницы",
        "[t] Алиса: Вопрос: нужен ли hotfix?",
    ]
    builder = ProtocolBuilder(default_config(provider="none"))
    protocol = builder.build(
        transcript_lines=lines,
        participants=[{"name": "Алиса"}, {"name": "Боб"}],
    )
    assert protocol.meta["mode"] == "extractive"
    assert protocol.decisions
    assert protocol.action_items
    assert protocol.open_questions
    md = render_protocol_md(protocol)
    assert "Протокол встречи" in md
    store = MeetingStore(tmp_path, "p1")
    store.write_protocol(protocol.to_dict(), md)
    assert store.protocol_json_path.exists()
    assert "Договорённости" in store.protocol_md_path.read_text(encoding="utf-8")


def test_llm_path_with_fake_provider() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="http://127.0.0.1:9/v1",
    )
    fake = FakeProvider(_sample_protocol_dict())
    builder = ProtocolBuilder(cfg, provider=fake)
    protocol = builder.build(
        transcript_lines=["[t] Алиса: текст " * 20],
        participants=[{"name": "Алиса"}],
    )
    assert protocol.topic == "Планирование релиза"
    assert fake.calls >= 1
    assert protocol.meta.get("provider") == "openai_compatible"


def test_hierarchical_chunks_trigger_merge() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="http://127.0.0.1:9/v1",
        context_limit_chars=80,
        chunk_overlap_chars=10,
    )
    fake = FakeProvider(_sample_protocol_dict())
    builder = ProtocolBuilder(cfg, provider=fake)
    long_lines = [f"[t] Алиса: реплика номер {i} про важное обсуждение" for i in range(30)]
    protocol = builder.build(transcript_lines=long_lines, participants=[{"name": "Алиса"}])
    assert fake.calls >= 2
    assert protocol.meta.get("mode") in {"hierarchical_merge", "full"}


def test_llm_failure_falls_back_extractive() -> None:
    class Boom:
        name = "openai_compatible"

        def complete(self, request: CompletionRequest) -> CompletionResult:
            raise RuntimeError("down")

    cfg = LlmConfig(provider="openai_compatible", base_url="http://127.0.0.1:9/v1")
    builder = ProtocolBuilder(cfg, provider=Boom())
    protocol = builder.build(
        transcript_lines=["[t] Алиса: Решили перенести дедлайн"],
        participants=[{"name": "Алиса"}],
    )
    assert protocol.meta["mode"] == "extractive"
    assert protocol.meta["warnings"]
