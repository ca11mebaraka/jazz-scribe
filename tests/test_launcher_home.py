"""Sanity checks for portable launcher home path handling."""

from __future__ import annotations

from pathlib import Path


def test_cmd_strips_trailing_backslash_before_quoted_app_home() -> None:
    text = Path("jazz-scribe.cmd").read_text(encoding="utf-8")
    assert "JAZZ_SCRIBE_HOME:~-1" in text
    assert 'set "JAZZ_SCRIBE_HOME=%JAZZ_SCRIBE_HOME:~0,-1%"' in text
    # Must not pass %~dp0 directly into a quoted --app-home (trailing \\ escapes ").
    assert '--app-home "%JAZZ_SCRIBE_HOME%"' in text
    assert '--app-home "%~dp0%"' not in text
