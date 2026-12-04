"""GigaChat provider stub (cloud; requires allow_cloud).

Full OAuth/token refresh lands when credentials and endpoint are configured.
For M3 we expose a clear error unless a compatible base_url override is used.
"""

from __future__ import annotations

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers.openai_compatible import OpenAICompatibleProvider
from jazz_scribe.llm.types import CompletionRequest, CompletionResult


class GigaChatProvider:
    name = "gigachat"

    def __init__(self, config: LlmConfig) -> None:
        if not config.allow_cloud:
            raise ValueError("GigaChat requires allow_cloud=true")
        # Prefer OpenAI-compatible gateway when base_url points to one.
        self._inner = OpenAICompatibleProvider(config)

    def complete(self, request: CompletionRequest) -> CompletionResult:
        result = self._inner.complete(request)
        return CompletionResult(content=result.content, model=result.model, provider=self.name)
