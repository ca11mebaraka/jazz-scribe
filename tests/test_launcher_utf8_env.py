"""Portable launchers must force UTF-8 stdio on Windows consoles."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cmd_sets_pythonutf8() -> None:
    text = (ROOT / "jazz-scribe.cmd").read_text(encoding="utf-8")
    assert "PYTHONUTF8=1" in text
    assert "PYTHONIOENCODING=utf-8" in text


def test_ps1_sets_pythonutf8() -> None:
    text = (ROOT / "jazz-scribe.ps1").read_text(encoding="utf-8")
    assert 'PYTHONUTF8 = "1"' in text or "$env:PYTHONUTF8" in text
    assert "PYTHONIOENCODING" in text
