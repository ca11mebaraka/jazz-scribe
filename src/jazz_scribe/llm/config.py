"""LLM configuration (no secrets in values — only env var names)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


def _is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"}


@dataclass(slots=True)
class LlmConfig:
    provider: str = "none"
    allow_cloud: bool = False
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "qwen2.5:1.5b-instruct-q4_K_M"
    api_key_env: str = "JAZZ_LLM_API_KEY"
    temperature: float = 0.2
    max_tokens: int = 2048
    context_limit_chars: int = 12_000
    chunk_overlap_chars: int = 400
    prompts_dir: Path = field(default_factory=lambda: Path("prompts/ru"))
    timeout_seconds: float = 60.0

    def validate(self) -> None:
        allowed = {"openai_compatible", "gigachat", "none"}
        if self.provider not in allowed:
            raise ValueError(f"unsupported llm.provider: {self.provider}")
        if self.provider == "gigachat" and not self.allow_cloud:
            raise ValueError("gigachat requires llm.allow_cloud=true")
        if self.provider == "openai_compatible" and not self.allow_cloud:
            if not _is_loopback(self.base_url):
                raise ValueError(
                    "remote openai_compatible base_url requires llm.allow_cloud=true "
                    "(default is local-only)"
                )


def default_config(*, provider: str | None = None) -> LlmConfig:
    """Product defaults: local-first; cloud only via explicit allow_cloud."""
    cfg = LlmConfig(provider=provider or "none", allow_cloud=False)
    cfg.validate()
    return cfg
