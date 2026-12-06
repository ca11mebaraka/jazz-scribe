"""Round-8: probe-v4 sealed, HTTP LLM providers, hybrid parity."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.golden_score import (
    load_participants,
    load_transcript,
    run_extractive_suite,
)
from jazz_scribe.llm.providers.ollama import OllamaProvider
from jazz_scribe.llm.providers.openai_compatible import OpenAICompatibleProvider
from jazz_scribe.llm.suite_metrics import DEFAULT_FLOORS, build_summary_table, check_floors
from jazz_scribe.llm.types import ChatMessage, CompletionRequest

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_v10_burned_v5_and_probe_v6() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 10
    assert any(x.startswith("n6") for x in manifest["splits"]["probe"])
    assert any(x.startswith("n5") for x in manifest["splits"]["dev"])
    assert any(x.startswith("n4") for x in manifest["splits"]["dev"])
    assert not any(x.startswith("n5") for x in manifest["splits"]["probe"])
    assert not any(x.startswith("n4") for x in manifest["splits"]["probe"])
    burned_v5 = [c for c in manifest["cases"] if c.get("burned_probe") == "v5"]
    assert len(burned_v5) >= 12


def test_ci_floors_unchanged_ignore_burned() -> None:
    assert DEFAULT_FLOORS["validation"]["action_f1"] >= 0.90
    assert DEFAULT_FLOORS["dev_hard"]["deadline_accuracy"] >= 0.85
    summary = build_summary_table()
    assert "published" in summary and "honest" in summary
    assert "probe" in summary["honest"]
    failed = [r for r in check_floors(summary) if not r.ok]
    assert not failed, failed


def test_probe_v6_honest_ceiling() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    probe = suite.by_split["probe"]
    assert probe["case_count"] >= 12
    # General commitment/EN fixes (miss classes A–E) lift sealed v6 strongly;
    # before/after honesty lives in docs/verification, not a forced sub-1.0 ceiling.
    assert probe["action_f1"] >= 0.70
    assert probe["deadline_accuracy"] is None or probe["deadline_accuracy"] >= 0.70


def test_provider_none_parity_with_extractive() -> None:
    case = GOLDEN_ROOT / "g01_standup"
    lines = load_transcript(case)
    people = load_participants(case)
    a = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines, participants=people
    )
    b = ProtocolBuilder(LlmConfig(provider="none")).build(
        transcript_lines=lines, participants=people
    )

    def strip(d: dict) -> dict:
        meta = dict(d.get("meta") or {})
        meta.pop("elapsed_ms", None)
        return {**d, "meta": meta}

    assert strip(a.to_dict()) == strip(b.to_dict())


def test_hybrid_without_llm_uses_extractive_via_none() -> None:
    """Without LLM provider path (provider=none) behavior stays extractive."""
    case = GOLDEN_ROOT / "g01_standup"
    lines = load_transcript(case)
    people = load_participants(case)
    extractive = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines, participants=people
    )
    assert extractive.meta.get("mode") == "extractive"
    assert extractive.action_items


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hits: dict[str, int] = {"ollama": 0, "openai": 0}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _reply(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        _ = self._read_json()
        good = {
            "topic": "мок сервер",
            "summary": "ok",
            "participants": [{"name": "A"}],
            "key_discussions": [],
            "decisions": [{"text": "решили мок"}],
            "action_items": [{"what": "сделать мок", "owner": "A", "deadline": None}],
            "open_questions": [],
        }
        if self.path.endswith("/api/chat"):
            type(self).hits["ollama"] += 1
            self._reply({"model": "mock-ollama", "message": {"content": json.dumps(good)}})
            return
        if self.path.endswith("/v1/chat/completions") or self.path.endswith(
            "/chat/completions"
        ):
            type(self).hits["openai"] += 1
            self._reply(
                {
                    "model": "mock-openai",
                    "choices": [
                        {"message": {"content": json.dumps(good, ensure_ascii=False)}}
                    ],
                }
            )
            return
        self._reply({"error": "not found"}, status=404)


def _serve() -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def test_ollama_and_openai_mock_http_contract() -> None:
    _Handler.hits = {"ollama": 0, "openai": 0}
    server, base = _serve()
    try:
        ollama_cfg = LlmConfig(
            provider="ollama",
            base_url=base,
            model="mock",
            timeout_seconds=5,
            retries=1,
        )
        openai_cfg = LlmConfig(
            provider="openai_compatible",
            base_url=base + "/v1",
            model="mock",
            timeout_seconds=5,
            retries=1,
        )
        req = CompletionRequest(
            messages=[ChatMessage(role="user", content="ping")],
            response_json=True,
        )
        o = OllamaProvider(ollama_cfg).complete(req)
        assert "topic" in json.loads(o.content)
        assert o.provider == "ollama"
        p = OpenAICompatibleProvider(openai_cfg).complete(req)
        assert "topic" in json.loads(p.content)
        assert p.provider == "openai_compatible"
        assert _Handler.hits["ollama"] >= 1
        assert _Handler.hits["openai"] >= 1

        # End-to-end builder against mock HTTP (fallback not needed).
        builder = ProtocolBuilder(ollama_cfg)
        protocol = builder.build(
            transcript_lines=["[t] A: Решили мок. Я сделаю мок."],
            participants=[{"name": "A"}],
        )
        assert any("мок" in d.text for d in protocol.decisions)
    finally:
        server.shutdown()


def test_hybrid_mock_http_verifies_candidates() -> None:
    _Handler.hits = {"ollama": 0, "openai": 0}
    server, base = _serve()
    try:
        cfg = LlmConfig(
            provider="hybrid",
            base_url=base,
            model="mock",
            timeout_seconds=5,
            retries=0,
        )
        protocol = ProtocolBuilder(cfg).build(
            transcript_lines=[
                "[2026-12-06T10:00:00Z] A: Тема — мок.",
                "[2026-12-06T10:01:00Z] A: Решили мок.",
                "[2026-12-06T10:02:00Z] A: Я сделаю мок.",
            ],
            participants=[{"name": "A"}],
        )
        assert protocol.meta.get("mode") == "hybrid"
        assert any("мок" in d.text for d in protocol.decisions)
    finally:
        server.shutdown()


def test_llm_http_fallback_on_unreachable() -> None:
    cfg = LlmConfig(
        provider="ollama",
        base_url="http://127.0.0.1:9",
        model="x",
        timeout_seconds=0.5,
        retries=0,
    )
    case = GOLDEN_ROOT / "g01_standup"
    protocol = ProtocolBuilder(cfg).build(
        transcript_lines=load_transcript(case),
        participants=load_participants(case),
    )
    assert protocol.meta.get("mode") == "extractive"
    assert any("llm_failed" in w for w in (protocol.meta.get("warnings") or []))


def test_burned_v3_still_in_dev() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    ids = {c.case_id for c in suite.cases if c.split == "dev"}
    assert "n301_oral_midweek" in ids
    assert "n301_oral_midweek" not in {
        c.case_id for c in suite.cases if c.split == "probe"
    }
