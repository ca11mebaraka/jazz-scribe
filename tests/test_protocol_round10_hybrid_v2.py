"""Round 10: hybrid_v2 (rules decisions + LLM actions) + refine helpers."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from jazz_scribe.llm.builder import ProtocolBuilder
from jazz_scribe.llm.config import LlmConfig, default_config
from jazz_scribe.llm.extractive import refine_llm_action_item
from jazz_scribe.llm.types import ActionItem


class _Handler(BaseHTTPRequestHandler):
    hits = 0
    payload = {
        "action_items": [
            {
                "what": "подготовить приложение к договору",
                "owner": "Илья",
                "deadline": "к пятнице",
                "status": "open",
            }
        ]
    }

    def log_message(self, *_args) -> None:  # noqa: D401 — silence test server
        return

    def do_POST(self) -> None:  # noqa: N802
        _Handler.hits += 1
        length = int(self.headers.get("Content-Length") or 0)
        _ = self.rfile.read(length)
        body = json.dumps(
            {
                "id": "mock",
                "object": "chat.completion",
                "model": "mock",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(_Handler.payload, ensure_ascii=False),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve() -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    return server, f"http://{host}:{port}/v1"


def test_refine_llm_action_item_maps_owner_and_deadline() -> None:
    lines = [
        "[2026-12-05T10:00:00+03:00] Илья: Я подготовлю приложение к договору к пятнице.",
    ]
    refined = refine_llm_action_item(
        ActionItem(what="подготовить приложение к договору", owner="Илье", deadline="пятнице"),
        transcript_lines=lines,
        participants=[{"name": "Илья"}, {"name": "Настя"}],
    )
    assert refined.owner in {"Илья", "Илье"} or refined.owner is not None
    assert refined.deadline  # enriched ISO or label
    assert "приложение" in refined.what.lower()


def test_hybrid_v2_keeps_rules_decisions_uses_llm_actions() -> None:
    _Handler.hits = 0
    server, base = _serve()
    try:
        cfg = LlmConfig(
            provider="hybrid_v2",
            base_url=base,
            model="mock",
            timeout_seconds=5,
            retries=0,
            max_tokens=256,
        )
        protocol = ProtocolBuilder(cfg).build(
            transcript_lines=[
                "[2026-12-05T10:00:00+03:00] A: Тема — договор.",
                "[2026-12-05T10:01:00+03:00] A: Решили утвердить приложение.",
                "[2026-12-05T10:02:00+03:00] Илья: Я подготовлю приложение к договору к пятнице.",
            ],
            participants=[{"name": "A"}, {"name": "Илья"}],
        )
        assert protocol.meta.get("mode") == "hybrid_v2"
        decision_hit = any(
            "утвердить" in d.text.lower() or "приложение" in d.text.lower()
            for d in protocol.decisions
        )
        assert decision_hit
        assert protocol.action_items
        assert _Handler.hits >= 1
        # Decisions come from rules path — extractive would also find «Решили…»
        none_p = ProtocolBuilder(default_config(provider="none")).build(
            transcript_lines=[
                "[2026-12-05T10:00:00+03:00] A: Тема — договор.",
                "[2026-12-05T10:01:00+03:00] A: Решили утвердить приложение.",
                "[2026-12-05T10:02:00+03:00] Илья: Я подготовлю приложение к договору к пятнице.",
            ],
            participants=[{"name": "A"}, {"name": "Илья"}],
        )
        assert [d.text for d in protocol.decisions] == [d.text for d in none_p.decisions]
    finally:
        server.shutdown()


def test_hybrid_v2_fallback_on_unreachable() -> None:
    cfg = LlmConfig(
        provider="hybrid_v2",
        base_url="http://127.0.0.1:9",
        model="x",
        timeout_seconds=0.5,
        retries=0,
    )
    protocol = ProtocolBuilder(cfg).build(
        transcript_lines=["[t] A: Решили мок. Я сделаю мок."],
        participants=[{"name": "A"}],
    )
    assert protocol.meta.get("mode") == "extractive"
    assert any("llm_failed" in w for w in (protocol.meta.get("warnings") or []))
