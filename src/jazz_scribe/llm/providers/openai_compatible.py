"""OpenAI-compatible chat completions client (/v1/chat/completions)."""

from __future__ import annotations

import os
from urllib.parse import urlparse

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers.http_util import post_json
from jazz_scribe.llm.types import CompletionRequest, CompletionResult


def _chat_completions_url(base_url: str) -> str:
    raw = base_url.rstrip("/")
    parsed = urlparse(raw)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/chat/completions"):
        return raw
    if path.endswith("/v1"):
        return raw + "/chat/completions"
    if path.endswith("/api") or path.endswith("/api/chat"):
        # Mistaken Ollama base — remap to OpenAI-compat on same host.
        root = f"{parsed.scheme}://{parsed.netloc}"
        return root + "/v1/chat/completions"
    # Bare host/port (and other non-special paths): insert /v1 before chat.
    return raw + "/v1/chat/completions"


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, config: LlmConfig) -> None:
        self._config = config

    def complete(self, request: CompletionRequest) -> CompletionResult:
        url = _chat_completions_url(self._config.base_url)
        body: dict = {
            "model": self._config.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.response_json:
            body["response_format"] = {"type": "json_object"}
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
        try:
            content = parsed["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("unexpected LLM response shape") from exc
        if not isinstance(content, str):
            raise RuntimeError("unexpected LLM response content type")
        model = str(parsed.get("model") or self._config.model)
        return CompletionResult(content=content, model=model, provider=self.name)
