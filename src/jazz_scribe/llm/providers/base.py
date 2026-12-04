"""LLM provider protocol."""

from __future__ import annotations

from typing import Protocol

from jazz_scribe.llm.types import CompletionRequest, CompletionResult


class LLMProvider(Protocol):
    name: str

    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Return model text. Must not log API keys or full secrets."""
