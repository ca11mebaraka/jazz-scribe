"""Windows resilience probes inside --self-check."""

from __future__ import annotations

import sys
from pathlib import Path

from helpers_portable_home import make_minimal_app_home

from jazz_scribe.self_check import run_self_check


def _minimal_home(tmp_path: Path) -> Path:
    return make_minimal_app_home(tmp_path / "app")


def test_self_check_cyrillic_path_and_no_admin(tmp_path: Path) -> None:
    home = _minimal_home(tmp_path)
    result = run_self_check(app_home=home)
    assert result.ok, result.failures
    joined = "\n".join(result.checks + result.warnings)
    assert "кириллиц" in joined.lower() or "Кириллиц" in joined or "кириллицей" in joined
    assert any("Program Files" in c for c in result.checks)


def test_self_check_chromium_missing_warns_with_hint(tmp_path: Path) -> None:
    home = _minimal_home(tmp_path)
    (home / "runtime").mkdir()
    (home / "runtime" / "browser").mkdir()
    result = run_self_check(app_home=home)
    # Missing chrome under runtime/browser → platform-specific install hint.
    warn_text = "\n".join(result.warnings)
    assert "Chromium" in warn_text or "chromium" in warn_text.lower()
    if sys.platform == "win32":
        assert "антивирус" in warn_text.lower()
    else:
        assert "PLAYWRIGHT_BROWSERS_PATH" in warn_text
        assert ".cmd" not in warn_text


def test_self_check_cp1252_warning(tmp_path: Path, monkeypatch) -> None:
    home = _minimal_home(tmp_path)

    class FakeOut:
        encoding = "cp1252"

    monkeypatch.setattr("sys.stdout", FakeOut())
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    result = run_self_check(app_home=home)
    warn_text = "\n".join(result.warnings)
    assert "cp1252" in warn_text.lower() or "UTF-8" in warn_text
