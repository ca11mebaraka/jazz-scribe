"""Portable faster-whisper download root."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.paths import faster_whisper_download_root, resolve_app_home


def test_faster_whisper_root_under_app_home(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path / "home"))
    root = faster_whisper_download_root()
    assert root == resolve_app_home() / "models" / "faster-whisper"
    assert root.is_dir()
