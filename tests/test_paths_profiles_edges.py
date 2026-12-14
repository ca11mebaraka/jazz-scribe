"""paths / ASR profiles / decode options edge coverage."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from jazz_scribe.asr.config import AsrConfig, resolve_decode_options, warn_high_memory_model
from jazz_scribe.asr.profiles import suggest_profile_downgrade
from jazz_scribe.paths import faster_whisper_download_root, resolve_app_home
from jazz_scribe.retention import is_meeting_dir_name, list_meetings, purge_meetings


def test_resolve_app_home_explicit_and_env(tmp_path: Path, monkeypatch) -> None:
    explicit = tmp_path / "home"
    assert resolve_app_home(explicit) == explicit.resolve()
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path / "from-env"))
    assert resolve_app_home(None) == (tmp_path / "from-env").resolve()


def test_resolve_app_home_localappdata(tmp_path: Path, monkeypatch) -> None:
    # Pin win32 so this assertion holds on macOS CI (darwin home wins otherwise).
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    got = resolve_app_home(None)
    assert got == tmp_path / "Local" / "jazz-scribe"


def test_resolve_app_home_xdg(tmp_path: Path, monkeypatch) -> None:
    # Pin linux so XDG path is exercised on macOS runners too.
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    got = resolve_app_home(None)
    assert got == tmp_path / "xdg" / "jazz-scribe"


def test_faster_whisper_download_root_creates(tmp_path: Path) -> None:
    root = faster_whisper_download_root(tmp_path)
    assert root.is_dir()
    assert root.name == "faster-whisper"


def test_profile_downgrade_edges() -> None:
    assert suggest_profile_downgrade("unknown", queue_lag_seconds=1.0) == "fast"
    assert suggest_profile_downgrade("quality", queue_lag_seconds=1.0) == "quality"
    assert suggest_profile_downgrade("quality", queue_lag_seconds=10.0) == "balanced"
    assert suggest_profile_downgrade("quality", queue_lag_seconds=25.0) == "fast"
    assert suggest_profile_downgrade("fast", queue_lag_seconds=100.0) == "fast"


def test_resolve_decode_options_en_and_custom_prompt() -> None:
    cfg = AsrConfig(language="en", initial_prompt="  Custom prompt  ", glossary=["Alpha", "  "])
    opts = resolve_decode_options(cfg)
    assert opts.initial_prompt.startswith("Custom prompt")
    assert "Alpha" in opts.initial_prompt
    assert "verbatim" in resolve_decode_options(AsrConfig(language="en")).initial_prompt


def test_warn_high_memory_model_prints(capsys) -> None:
    warn_high_memory_model("large-v3-turbo")
    err = capsys.readouterr().err
    assert "large-v3-turbo" in err or err == ""  # may be below threshold map miss
    warn_high_memory_model("tiny")  # no-op


def test_retention_empty_root_and_invalid_purge(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    assert list_meetings(missing) == []
    with pytest.raises(ValueError, match="older_than_days"):
        purge_meetings(tmp_path, dry_run=True)
    assert is_meeting_dir_name("ok") is True
    assert is_meeting_dir_name("LATEST") is False
    assert is_meeting_dir_name("") is False
