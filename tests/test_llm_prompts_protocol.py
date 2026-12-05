"""Protocol prompts loader + provider thin wrappers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.prompts import load_template, render_template, resolve_prompts_dir
from jazz_scribe.llm.providers.none_provider import NoneProvider
from jazz_scribe.llm.providers.openai_compatible import OpenAICompatibleProvider
from jazz_scribe.llm.types import ChatMessage, CompletionRequest


def test_resolve_prompts_dir_package_and_configured(tmp_path: Path) -> None:
    d = tmp_path / "prompts"
    d.mkdir()
    assert resolve_prompts_dir(d) == d
    # package prompts should exist in repo checkout
    got = resolve_prompts_dir(None)
    assert got.exists()
    # Missing configured path falls through to package / cwd prompts (not an error).
    assert resolve_prompts_dir(tmp_path / "nope").exists()


def test_load_and_render_template(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_text("Hello {{name}}!", encoding="utf-8")
    assert load_template(tmp_path, "x.txt") == "Hello {{name}}!"
    assert render_template("Hello {{name}}!", name="Ann") == "Hello Ann!"


def test_none_provider_refuses_complete() -> None:
    p = NoneProvider()
    req = CompletionRequest(messages=[ChatMessage(role="user", content="hi")])
    with pytest.raises(RuntimeError, match="extractive"):
        p.complete(req)


def test_gigachat_requires_cloud_flag() -> None:
    cfg = LlmConfig(provider="gigachat", allow_cloud=False)
    with pytest.raises(ValueError):
        cfg.validate()


def test_openai_compatible_http_error_path() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="http://127.0.0.1:9/v1",
        model="m",
    )
    cfg.validate()
    provider = OpenAICompatibleProvider(cfg)
    req = CompletionRequest(messages=[ChatMessage(role="user", content="hi")])
    with patch("urllib.request.urlopen", side_effect=OSError("down")):
        try:
            provider.complete(req)
        except Exception:  # noqa: BLE001
            pass
