"""LLM configuration (no secrets in values — only env var names)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


def _is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"}


ALLOWED_PROVIDERS = {
    "none",
    "ollama",
    "openai_compatible",
    "gigachat",
    "hybrid",
    "hybrid_v2",
    "mock",
}


@dataclass(slots=True)
class LlmConfig:
    provider: str = "none"
    allow_cloud: bool = False
    base_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:1.5b-instruct-q4_K_M"
    api_key_env: str = "JAZZ_LLM_API_KEY"
    temperature: float = 0.2
    max_tokens: int = 2048
    context_limit_chars: int = 12_000
    chunk_overlap_chars: int = 400
    prompts_dir: Path = field(default_factory=lambda: Path("prompts/ru"))
    timeout_seconds: float = 60.0
    retries: int = 2
    retry_backoff_seconds: float = 0.4
    # hybrid | hierarchical | extractive (derived from provider when unset)
    mode: str | None = None

    def validate(self) -> None:
        if self.provider not in ALLOWED_PROVIDERS:
            raise ValueError(f"unsupported llm.provider: {self.provider}")
        if self.provider == "gigachat" and not self.allow_cloud:
            raise ValueError("gigachat requires llm.allow_cloud=true")
        if self.provider in {
            "openai_compatible",
            "ollama",
            "hybrid",
            "hybrid_v2",
        } and not self.allow_cloud:
            if not _is_loopback(self.base_url):
                raise ValueError(
                    "remote LLM base_url requires llm.allow_cloud=true "
                    "(default is local-only)"
                )
        # Cloud keys: only when explicitly enabled + env present for remote hosts.
        if self.allow_cloud and not _is_loopback(self.base_url):
            key = os.environ.get(self.api_key_env)
            if not key:
                raise ValueError(
                    f"cloud LLM requires env {self.api_key_env} when allow_cloud=true "
                    "and base_url is not loopback"
                )

    def resolved_mode(self) -> str:
        if self.mode:
            return self.mode
        if self.provider == "hybrid":
            return "hybrid"
        if self.provider == "hybrid_v2":
            return "hybrid_v2"
        if self.provider == "none":
            return "extractive"
        return "hierarchical"


def default_config(*, provider: str | None = None, mode: str | None = None) -> LlmConfig:
    """Product defaults: local-first; cloud only via explicit allow_cloud + key."""
    cfg = LlmConfig(provider=provider or "none", allow_cloud=False, mode=mode)
    # Ollama-native default base; OpenAI-compat callers may set .../v1.
    if cfg.provider == "openai_compatible" and cfg.base_url.rstrip("/").endswith(
        ("11434", "11434/")
    ):
        cfg.base_url = "http://127.0.0.1:11434/v1"
    cfg.validate()
    return cfg
