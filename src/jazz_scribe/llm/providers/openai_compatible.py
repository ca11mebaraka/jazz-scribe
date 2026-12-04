"""OpenAI-compatible chat completions client (stdlib urllib)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.types import CompletionRequest, CompletionResult


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, config: LlmConfig) -> None:
        self._config = config

    def complete(self, request: CompletionRequest) -> CompletionResult:
        url = self._config.base_url.rstrip("/") + "/chat/completions"
        body: dict = {
            "model": self._config.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.response_json:
            body["response_format"] = {"type": "json_object"}
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        api_key = os.environ.get(self._config.api_key_env)
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self._config.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            # Do not include request headers (may contain Authorization).
            raise RuntimeError(f"LLM HTTP {exc.code} from {url}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM unreachable at {url}") from exc
        parsed = json.loads(raw)
        try:
            content = parsed["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("unexpected LLM response shape") from exc
        model = str(parsed.get("model") or self._config.model)
        return CompletionResult(content=content, model=model, provider=self.name)
