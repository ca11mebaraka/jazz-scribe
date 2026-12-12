"""Provider factory."""

from __future__ import annotations

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers.base import LLMProvider
from jazz_scribe.llm.providers.gigachat import GigaChatProvider
from jazz_scribe.llm.providers.mock import MockLLMProvider
from jazz_scribe.llm.providers.none_provider import NoneProvider
from jazz_scribe.llm.providers.ollama import OllamaProvider
from jazz_scribe.llm.providers.openai_compatible import OpenAICompatibleProvider


def build_provider(config: LlmConfig) -> LLMProvider:
    config.validate()
    if config.provider == "none":
        return NoneProvider()
    if config.provider == "mock":
        return MockLLMProvider()
    if config.provider == "ollama":
        return OllamaProvider(config)
    if config.provider == "openai_compatible":
        # Explicit choice always uses OpenAI-compat transport (JS-LLM-0001 / #235).
        return OpenAICompatibleProvider(config)
    if config.provider in {"hybrid", "hybrid_v2"}:
        # hybrid / hybrid_v2 use OpenAI-compat or Ollama via base_url shape.
        if "/v1" in config.base_url.rstrip("/"):
            return OpenAICompatibleProvider(config)
        return OllamaProvider(config)
    if config.provider == "gigachat":
        return GigaChatProvider(config)
    raise ValueError(f"unknown provider: {config.provider}")


__all__ = [
    "LLMProvider",
    "MockLLMProvider",
    "NoneProvider",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "GigaChatProvider",
    "build_provider",
]
