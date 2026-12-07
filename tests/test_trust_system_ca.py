"""A corporate TLS-inspecting proxy breaks Node's bundled CA list.

The operator hits ``SELF_SIGNED_CERT_IN_CHAIN`` while Playwright downloads
Chromium over a DLP-inspected link.  The Windows certificate store already
trusts the internal root (Chromium and Python use it), so the fix is to make
Node use it too — but only when asked, because the store is broad.
"""

from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.live import LivePaths, _bridge_env, ensure_chromium


class _Pipeline:
    bot_base_name = "jazz-scribe"
    mode_in_name = False


def _paths(tmp_path: Path) -> LivePaths:
    home = tmp_path / "app"
    return LivePaths(
        home=home,
        meetings_root=home / "meetings",
        logs_dir=home / "logs",
        browser_dir=home / "runtime" / "browser",
        bridge=home / "bridge",
        bundle=home / "bridge" / "browser" / "join_host.bundle.js",
        node_exe=home / "runtime" / "node" / "node.exe",
        env_file=home / ".env",
    )


def test_chromium_install_opts_into_system_store(tmp_path, monkeypatch) -> None:
    paths = _paths(tmp_path)
    browser = paths.browser_dir / "chromium-1255" / "chrome-win64"
    browser.mkdir(parents=True)
    (browser / "chrome.exe").write_bytes(b"stub")
    # A marker short-circuits the download; we only assert on the environment.
    seen: dict[str, str] = {}

    def _fake_run(cmd, cwd=None, env=None, check=False):  # noqa: ANN001, ARG001
        seen.update(env or {})

        class _P:
            returncode = 0

        return _P()

    monkeypatch.setattr("jazz_scribe.live.subprocess.run", _fake_run)
    (paths.browser_dir / "chromium-1255" / "chrome-win64" / "chrome.exe").unlink()
    (paths.browser_dir).mkdir(parents=True, exist_ok=True)
    cli = paths.bridge / "node_modules" / "playwright-core" / "cli.js"
    cli.parent.mkdir(parents=True, exist_ok=True)
    cli.write_text("//")
    paths.node_exe.parent.mkdir(parents=True, exist_ok=True)
    paths.node_exe.write_text("")

    ensure_chromium(paths, trust_system_ca=True)
    assert seen.get("NODE_USE_SYSTEM_CA") == "1"
    assert seen.get("PLAYWRIGHT_BROWSERS_PATH") == str(paths.browser_dir)


def test_chromium_install_leaves_store_alone_by_default(tmp_path, monkeypatch) -> None:
    paths = _paths(tmp_path)
    paths.browser_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, str] = {}

    def _fake_run(cmd, cwd=None, env=None, check=False):  # noqa: ANN001, ARG001
        seen.update(env or {})

        class _P:
            returncode = 0

        return _P()

    monkeypatch.setattr("jazz_scribe.live.subprocess.run", _fake_run)
    monkeypatch.delenv("NODE_USE_SYSTEM_CA", raising=False)
    cli = paths.bridge / "node_modules" / "playwright-core" / "cli.js"
    cli.parent.mkdir(parents=True, exist_ok=True)
    cli.write_text("//")
    paths.node_exe.parent.mkdir(parents=True, exist_ok=True)
    paths.node_exe.write_text("")

    ensure_chromium(paths)
    assert "NODE_USE_SYSTEM_CA" not in seen


def test_bridge_env_forwards_flag_to_child(tmp_path) -> None:
    paths = _paths(tmp_path)
    env = _bridge_env(paths, _Pipeline(), trust_system_ca=True)
    assert env["NODE_USE_SYSTEM_CA"] == "1"

    os.environ.pop("NODE_USE_SYSTEM_CA", None)
    plain = _bridge_env(paths, _Pipeline())
    assert "NODE_USE_SYSTEM_CA" not in plain
