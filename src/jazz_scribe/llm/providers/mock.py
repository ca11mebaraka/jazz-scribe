"""Deterministic mock LLM for contract tests (no network)."""

from __future__ import annotations

import json
from typing import Any

from jazz_scribe.llm.types import CompletionRequest, CompletionResult


class MockLLMProvider:
    """Returns canned JSON protocol payloads for ProtocolBuilder contract tests."""

    name = "mock"

    def __init__(
        self,
        *,
        responses: list[str] | None = None,
        protocol: dict[str, Any] | None = None,
        fail_times: int = 0,
    ) -> None:
        self._queue = list(responses or [])
        if protocol is not None and not self._queue:
            self._queue.append(json.dumps(protocol, ensure_ascii=False))
        self._fail_times = fail_times
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        if self._fail_times > 0:
            self._fail_times -= 1
            raise RuntimeError("mock_llm_forced_failure")
        if self._queue:
            content = self._queue.pop(0)
        else:
            content = json.dumps(
                {
                    "topic": "mock",
                    "summary": "mock summary",
                    "participants": [],
                    "key_discussions": [],
                    "decisions": [],
                    "action_items": [],
                    "open_questions": [],
                },
                ensure_ascii=False,
            )
        return CompletionResult(content=content, model="mock", provider=self.name)
