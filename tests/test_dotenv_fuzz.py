"""Fuzz / adversarial inputs for dotenv and LLM config validation."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.dotenv_util import load_dotenv
from jazz_scribe.llm.config import LlmConfig, default_config


def test_dotenv_empty_key_skipped(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text("=novalue\nJAZZ_FUZZ_OK=1\n", encoding="utf-8")
    monkeypatch.delenv("JAZZ_FUZZ_OK", raising=False)
    loaded = load_dotenv(env, override=True)
    assert "JAZZ_FUZZ_OK" in loaded
    assert os.environ["JAZZ_FUZZ_OK"] == "1"


def test_dotenv_quoted_values(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "JAZZ_FUZZ_Q1=\"hello world\"\nJAZZ_FUZZ_Q2='single'\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("JAZZ_FUZZ_Q1", raising=False)
    monkeypatch.delenv("JAZZ_FUZZ_Q2", raising=False)
    load_dotenv(env, override=True)
    assert os.environ["JAZZ_FUZZ_Q1"] == "hello world"
    assert os.environ["JAZZ_FUZZ_Q2"] == "single"


def test_dotenv_missing_file() -> None:
    assert load_dotenv(Path("/nonexistent/path/.env.nope")) == []


def test_dotenv_override_true(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_FUZZ_OVR", "old")
    env = tmp_path / ".env"
    env.write_text("JAZZ_FUZZ_OVR=new\n", encoding="utf-8")
    loaded = load_dotenv(env, override=True)
    assert "JAZZ_FUZZ_OVR" in loaded
    assert os.environ["JAZZ_FUZZ_OVR"] == "new"


@given(
    st.lists(
        st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs", "Cc"),
                blacklist_characters="\x00",
            ),
            min_size=0,
            max_size=40,
        ),
        min_size=0,
        max_size=8,
    )
)
@settings(max_examples=40, deadline=None)
def test_dotenv_fuzz_never_raises(lines: list[str]) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        env = Path(td) / "fuzz.env"
        body = "\n".join([*lines, "JAZZ_FUZZ_SAFE=1"]) + "\n"
        env.write_text(body, encoding="utf-8")
        load_dotenv(env, override=True)


def test_llm_config_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="unsupported llm.provider"):
        LlmConfig(provider="azure-openai").validate()


def test_llm_config_gigachat_requires_allow_cloud() -> None:
    with pytest.raises(ValueError, match="allow_cloud"):
        LlmConfig(provider="gigachat", allow_cloud=False).validate()


def test_llm_config_remote_openai_requires_allow_cloud() -> None:
    with pytest.raises(ValueError, match="allow_cloud"):
        LlmConfig(
            provider="openai_compatible",
            allow_cloud=False,
            base_url="https://api.example.com/v1",
        ).validate()


def test_llm_config_loopback_ok_without_cloud() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="http://127.0.0.1:11434/v1",
    )
    cfg.validate()


def test_default_config_none() -> None:
    cfg = default_config()
    assert cfg.provider == "none"
