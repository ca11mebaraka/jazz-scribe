"""Provider factory."""

from __future__ import annotations

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.providers.base import LLMProvider
from jazz_scribe.llm.providers.gigachat import GigaChatProvider
from jazz_scribe.llm.providers.none_provider import NoneProvider
from jazz_scribe.llm.providers.openai_compatible import OpenAICompatibleProvider


def build_provider(config: LlmConfig) -> LLMProvider:
    config.validate()
    if config.provider == "none":
        return NoneProvider()
    if config.provider == "openai_compatible":
        return OpenAICompatibleProvider(config)
    if config.provider == "gigachat":
        return GigaChatProvider(config)
    raise ValueError(f"unknown provider: {config.provider}")
