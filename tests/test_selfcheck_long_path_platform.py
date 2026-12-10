"""Windows MAX_PATH self-check probe is win32-only (no false WARN on darwin/linux)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from helpers_portable_home import make_minimal_app_home

from jazz_scribe.self_check import run_self_check

_WIN_PATH_WARN = "лимиту Windows (~260)"


def _deep_home(tmp_path: Path) -> Path:
    """Home deep enough that the win32 probe would WARN (path_len >= 240)."""
    home = tmp_path / ("deep-" + "я" * 80) / "jazz-scribe-home"
    home.mkdir(parents=True)
    return home


def _plant_stub_node_exe(home: Path) -> None:
    """Avoid shutil.which('node') under monkeypatched win32 (Linux has no _winapi)."""
    node = home / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True, exist_ok=True)
    node.write_bytes(b"stub")


def test_self_check_long_path_warn_absent_on_darwin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    result = run_self_check(app_home=_deep_home(tmp_path))
    joined = "\n".join(result.checks + result.warnings + result.failures)
    assert _WIN_PATH_WARN not in joined
    assert "long path probe ok" not in joined.casefold()


def test_self_check_long_path_warn_absent_on_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    result = run_self_check(app_home=_deep_home(tmp_path))
    joined = "\n".join(result.checks + result.warnings + result.failures)
    assert _WIN_PATH_WARN not in joined
    assert "long path probe ok" not in joined.casefold()


def test_self_check_long_path_warn_present_on_win32(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    home = _deep_home(tmp_path)
    _plant_stub_node_exe(home)
    result = run_self_check(app_home=home)
    joined = "\n".join(result.checks + result.warnings + result.failures)
    # Deep home must surface the proximity WARN (same threshold as product).
    assert _WIN_PATH_WARN in joined


def test_self_check_short_home_win32_still_runs_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    home = make_minimal_app_home(tmp_path / "app")
    _plant_stub_node_exe(home)
    result = run_self_check(app_home=home)
    joined = "\n".join(result.checks + result.warnings)
    assert "long path probe ok" in joined.casefold() or "длинн" in joined.casefold()
