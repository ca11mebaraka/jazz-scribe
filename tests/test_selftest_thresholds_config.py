"""Thresholds load from config/selftest.toml."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.thresholds import default_config_path, thresholds_for


def test_default_config_exists() -> None:
    assert default_config_path().is_file()


def test_thresholds_for_reads_toml_quality() -> None:
    thr = thresholds_for("quality", config_path=default_config_path())
    assert thr.max_wer == 0.25
    assert thr.max_cer == 0.15


def test_missing_config_falls_back(tmp_path: Path) -> None:
    thr = thresholds_for("balanced", config_path=tmp_path / "missing.toml")
    assert thr.max_wer == 0.35
