"""Tests for secret helpers — never assert on real secret values."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.secrets import (
    SecretMissingError,
    jazz_sdk_key_status,
    load_jazz_sdk_key,
)


def test_jazz_sdk_key_status_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    present, length = jazz_sdk_key_status()
    assert present is False
    assert length == 0


def test_jazz_sdk_key_status_present_reports_length_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "x" * 17)
    present, length = jazz_sdk_key_status()
    assert present is True
    assert length == 17


def test_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "unit-test-key-not-real")
    monkeypatch.delenv("JAZZ_SDK_KEY_FILE", raising=False)
    assert load_jazz_sdk_key() == "unit-test-key-not-real"


def test_load_from_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    path = tmp_path / "jazz_sdk_key"
    path.write_text("file-key-not-real\n", encoding="utf-8")
    monkeypatch.setenv("JAZZ_SDK_KEY_FILE", str(path))
    assert load_jazz_sdk_key() == "file-key-not-real"


def test_load_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.delenv("JAZZ_SDK_KEY_FILE", raising=False)
    with pytest.raises(SecretMissingError):
        load_jazz_sdk_key()
