"""No-op provider — orchestrator uses extractive path."""

from __future__ import annotations

from jazz_scribe.llm.types import CompletionRequest, CompletionResult


class NoneProvider:
    name = "none"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        raise RuntimeError("NoneProvider does not perform LLM calls; use extractive builder")
