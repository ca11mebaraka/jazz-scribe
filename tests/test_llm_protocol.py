from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers import build_provider
from jazz_scribe.llm.providers.gigachat import GigaChatProvider
from jazz_scribe.llm.providers.ollama import OllamaProvider
from jazz_scribe.llm.providers.openai_compatible import (
    OpenAICompatibleProvider,
    _chat_completions_url,
)
from jazz_scribe.llm.types import ChatMessage, CompletionRequest, CompletionResult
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
        "open_questions": [{"question": "Нужен ли hotfix?"}],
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
    assert isinstance(protocol.meta.get("elapsed_ms"), int)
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
    assert isinstance(protocol.meta.get("elapsed_ms"), int)
    assert protocol.open_questions[0] == "Нужен ли hotfix?"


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
    assert isinstance(protocol.meta.get("elapsed_ms"), int)


def test_llm_validation_failure_falls_back_extractive() -> None:
    class BadPayload:
        name = "openai_compatible"

        def complete(self, request: CompletionRequest) -> CompletionResult:
            payload = {
                "schema_version": "1.0",
                "language": "ru",
                "topic": "",
                "participants": [],
                "summary": "",
                "key_discussions": [],
                "decisions": [],
                "action_items": [],
                "open_questions": [],
                "meta": {},
            }
            return CompletionResult(
                content=json.dumps(payload, ensure_ascii=False),
                model="bad",
                provider=self.name,
            )

    cfg = LlmConfig(provider="openai_compatible", base_url="http://127.0.0.1:9/v1")
    builder = ProtocolBuilder(cfg, provider=BadPayload())
    protocol = builder.build(
        transcript_lines=["[t] Алиса: Решили перенести дедлайн"],
        participants=[{"name": "Алиса"}],
    )
    assert protocol.meta["mode"] == "extractive"
    assert protocol.meta["warnings"]


def test_openai_compatible_provider_hits_localhost_http(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _sample_protocol_dict()
    seen: dict[str, object] = {"auth": None, "body": None}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = self.rfile.read(length)
            assert self.path.endswith("/chat/completions")
            data = json.dumps(
                {
                    "model": "local-test",
                    "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("JAZZ_LLM_API_KEY", "unit-test-key-not-real")
        cfg = LlmConfig(
            provider="openai_compatible",
            allow_cloud=False,
            base_url=f"http://127.0.0.1:{port}/v1",
            model="local-test",
            api_key_env="JAZZ_LLM_API_KEY",
            timeout_seconds=5,
        )
        provider = OpenAICompatibleProvider(cfg)
        result = provider.complete(
            CompletionRequest(
                messages=[ChatMessage(role="user", content="ping")],
                response_json=True,
            )
        )
        assert json.loads(result.content)["topic"] == "Планирование релиза"
        assert result.provider == "openai_compatible"
        assert seen["auth"] == "Bearer unit-test-key-not-real"
        body = json.loads(seen["body"])  # type: ignore[arg-type]
        assert body["model"] == "local-test"
        assert body["response_format"]["type"] == "json_object"

        # Full builder path through real HTTP provider
        builder = ProtocolBuilder(cfg, provider=provider)
        protocol = builder.build(
            transcript_lines=["[t] Алиса: короткий текст"],
            participants=[{"name": "Алиса"}],
        )
        assert protocol.topic == "Планирование релиза"
    finally:
        server.shutdown()


def test_protocol_cli_rejects_cloud_without_allow(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from jazz_scribe.cli import main

    MeetingStore(tmp_path, "m")
    code = main(["protocol", str(tmp_path / "m"), "--provider", "gigachat"])
    err = capsys.readouterr().err
    assert code == 2
    assert "allow_cloud" in err
    assert "Неожиданная" not in err

    code = main(
        [
            "protocol",
            str(tmp_path / "m"),
            "--provider",
            "openai_compatible",
            "--base-url",
            "http://example.com/v1",
        ]
    )
    err = capsys.readouterr().err
    assert code == 2
    assert "allow_cloud" in err
    assert "Неожиданная" not in err


def test_protocol_cli_missing_cloud_key_is_not_cloud_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from jazz_scribe.cli import main

    monkeypatch.delenv("JAZZ_LLM_API_KEY", raising=False)
    MeetingStore(tmp_path, "m")
    code = main(
        [
            "protocol",
            str(tmp_path / "m"),
            "--provider",
            "openai_compatible",
            "--base-url",
            "http://example.com/v1",
            "--allow-cloud",
        ]
    )
    err = capsys.readouterr().err
    assert code == 2
    assert "JAZZ_LLM_API_KEY" in err
    assert "выключено" not in err
    assert "Неожиданная" not in err


def test_gigachat_provider_uses_openai_compatible_transport() -> None:
    cfg = LlmConfig(
        provider="gigachat",
        allow_cloud=True,
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5:1.5b-instruct",
    )
    provider = build_provider(cfg)
    assert isinstance(provider, GigaChatProvider)


def test_build_provider_openai_compatible_ignores_v1_heuristic() -> None:
    """JS-LLM-0001: explicit openai_compatible must not fall through to Ollama."""
    bare = LlmConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8080",
        allow_cloud=False,
    )
    with_v1 = LlmConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8080/v1",
        allow_cloud=False,
    )
    assert isinstance(build_provider(bare), OpenAICompatibleProvider)
    assert build_provider(bare).name == "openai_compatible"
    assert isinstance(build_provider(with_v1), OpenAICompatibleProvider)


def test_build_provider_ollama_and_hybrid_url_heuristic_unchanged() -> None:
    ollama = LlmConfig(provider="ollama", base_url="http://127.0.0.1:11434")
    assert isinstance(build_provider(ollama), OllamaProvider)
    assert build_provider(ollama).name == "ollama"

    hybrid_native = LlmConfig(provider="hybrid", base_url="http://127.0.0.1:11434")
    hybrid_v1 = LlmConfig(provider="hybrid", base_url="http://127.0.0.1:11434/v1")
    hybrid_v2_native = LlmConfig(provider="hybrid_v2", base_url="http://127.0.0.1:11434")
    hybrid_v2_v1 = LlmConfig(provider="hybrid_v2", base_url="http://127.0.0.1:11434/v1")
    assert isinstance(build_provider(hybrid_native), OllamaProvider)
    assert isinstance(build_provider(hybrid_v1), OpenAICompatibleProvider)
    assert isinstance(build_provider(hybrid_v2_native), OllamaProvider)
    assert isinstance(build_provider(hybrid_v2_v1), OpenAICompatibleProvider)


def test_openai_compatible_chat_url_normalizes_bare_base() -> None:
    assert (
        _chat_completions_url("http://127.0.0.1:8080")
        == "http://127.0.0.1:8080/v1/chat/completions"
    )
    assert (
        _chat_completions_url("http://127.0.0.1:8080/v1")
        == "http://127.0.0.1:8080/v1/chat/completions"
    )
    assert (
        _chat_completions_url("http://127.0.0.1:8080/v1/chat/completions")
        == "http://127.0.0.1:8080/v1/chat/completions"
    )
    assert (
        _chat_completions_url("http://127.0.0.1:11434/api")
        == "http://127.0.0.1:11434/v1/chat/completions"
    )


def test_openai_compatible_cloud_stays_off_by_default() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8080",
    )
    assert cfg.allow_cloud is False
    cfg.validate()
    with pytest.raises(ValueError, match="allow_cloud"):
        LlmConfig(
            provider="openai_compatible",
            base_url="https://api.example.com/v1",
            allow_cloud=False,
        ).validate()
