from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.dotenv_util import load_dotenv


def test_load_dotenv_sets_missing_keys(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_TEST_DOTENV_A", raising=False)
    env = tmp_path / ".env"
    env.write_text("JAZZ_TEST_DOTENV_A=one\n# comment\nJAZZ_TEST_DOTENV_B=two\n", encoding="utf-8")
    loaded = load_dotenv(env)
    assert "JAZZ_TEST_DOTENV_A" in loaded
    assert os.environ["JAZZ_TEST_DOTENV_A"] == "one"
    assert os.environ["JAZZ_TEST_DOTENV_B"] == "two"


def test_load_dotenv_does_not_override(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_TEST_DOTENV_KEEP", "existing")
    env = tmp_path / ".env"
    env.write_text("JAZZ_TEST_DOTENV_KEEP=new\n", encoding="utf-8")
    loaded = load_dotenv(env)
    assert loaded == []
    assert os.environ["JAZZ_TEST_DOTENV_KEEP"] == "existing"
