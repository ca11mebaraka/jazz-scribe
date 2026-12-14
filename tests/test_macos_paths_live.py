"""Darwin path / live binary resolution (monkeypatch; runs on Linux CI)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from jazz_scribe.live import ensure_chromium, resolve_live_paths
from jazz_scribe.paths import resolve_app_home


def test_resolve_app_home_darwin_application_support(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    got = resolve_app_home(None)
    assert got == tmp_path / "Library" / "Application Support" / "jazz-scribe"


def test_resolve_app_home_darwin_honors_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    override = tmp_path / "override-home"
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(override))
    assert resolve_app_home(None) == override.resolve()


def test_resolve_app_home_windows_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert resolve_app_home(None) == tmp_path / "Local" / "jazz-scribe"


def test_resolve_app_home_linux_xdg_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert resolve_app_home(None) == tmp_path / "xdg" / "jazz-scribe"


def test_resolve_live_paths_darwin_uses_node_without_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    node = tmp_path / "runtime" / "node" / "node"
    node.parent.mkdir(parents=True)
    node.write_text("#!/bin/sh\n", encoding="utf-8")
    paths = resolve_live_paths(tmp_path)
    assert paths.node_exe == node.resolve() or paths.node_exe == node
    assert paths.node_exe.name == "node"
    assert not str(paths.node_exe).endswith(".exe")


def test_resolve_live_paths_win32_still_prefers_node_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    node = tmp_path / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    paths = resolve_live_paths(tmp_path)
    assert paths.node_exe.name == "node.exe"


def test_ensure_chromium_darwin_hint_avoids_cmd_powershell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    from jazz_scribe.live import LivePaths

    paths = LivePaths(
        home=tmp_path,
        bridge=tmp_path / "bridge",
        meetings_root=tmp_path / "meetings",
        logs_dir=tmp_path / "logs",
        env_file=tmp_path / ".env",
        browser_dir=tmp_path / "runtime" / "browser",
        node_exe=tmp_path / "runtime" / "node" / "node",
        bundle=tmp_path / "bridge" / "browser" / "join_host.bundle.js",
    )
    with pytest.raises(RuntimeError) as excinfo:
        ensure_chromium(paths)
    msg = str(excinfo.value)
    assert ".cmd" not in msg
    assert "PowerShell" not in msg.casefold()
    assert "set PLAYWRIGHT" not in msg
    assert "PLAYWRIGHT_BROWSERS_PATH" in msg


def test_ensure_chromium_finds_mac_chromium_binary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    from jazz_scribe.live import LivePaths

    browser = tmp_path / "runtime" / "browser"
    chrome = browser / "chromium-123" / "chrome-mac" / "Chromium"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"stub")
    paths = LivePaths(
        home=tmp_path,
        bridge=tmp_path / "bridge",
        meetings_root=tmp_path / "meetings",
        logs_dir=tmp_path / "logs",
        env_file=tmp_path / ".env",
        browser_dir=browser,
        node_exe=tmp_path / "node",
        bundle=tmp_path / "bundle.js",
    )
    ensure_chromium(paths)  # must return without install when marker exists
