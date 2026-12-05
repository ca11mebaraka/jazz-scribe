"""Ollama-compatible /api/chat provider (local-first)."""

from __future__ import annotations

import os
from urllib.parse import urlparse

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers.http_util import post_json
from jazz_scribe.llm.types import CompletionRequest, CompletionResult


def _api_chat_url(base_url: str) -> str:
    """Accept http://host:11434 or .../api or .../api/chat."""
    raw = base_url.rstrip("/")
    parsed = urlparse(raw)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/api/chat"):
        return raw
    if path.endswith("/api"):
        return raw + "/chat"
    if path.endswith("/v1") or path.endswith("/v1/chat/completions"):
        # Mistaken OpenAI base — remap to native Ollama API root.
        root = f"{parsed.scheme}://{parsed.netloc}"
        return root + "/api/chat"
    return raw + "/api/chat"


class OllamaProvider:
    name = "ollama"

    def __init__(self, config: LlmConfig) -> None:
        self._config = config

    def complete(self, request: CompletionRequest) -> CompletionResult:
        url = _api_chat_url(self._config.base_url)
        body: dict = {
            "model": self._config.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        if request.response_json:
            body["format"] = "json"
        headers: dict[str, str] = {}
        api_key = os.environ.get(self._config.api_key_env)
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        parsed = post_json(
            url,
            body,
            headers=headers or None,
            timeout_seconds=self._config.timeout_seconds,
            retries=self._config.retries,
            backoff_seconds=self._config.retry_backoff_seconds,
            provider=self.name,
            model=self._config.model,
        )
        content = parsed.get("message", {}).get("content")
        if not isinstance(content, str):
            raise RuntimeError("unexpected Ollama response shape")
        model = str(parsed.get("model") or self._config.model)
        return CompletionResult(content=content, model=model, provider=self.name)
