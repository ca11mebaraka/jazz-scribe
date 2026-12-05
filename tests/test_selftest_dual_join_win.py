"""Windows-portable dual-join launch hardening (no npx / clear infra errors)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from jazz_scribe.selftest.dual_join import (
    ensure_spike_bundle,
    resolve_node_exe,
    run_dual_join,
)


def test_resolve_node_prefers_portable_exe(tmp_path: Path) -> None:
    node = tmp_path / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    assert resolve_node_exe(tmp_path) == node


def test_ensure_spike_bundle_uses_prebuilt_without_esbuild(tmp_path: Path) -> None:
    bridge = tmp_path / "bridge"
    scripts = bridge / "scripts"
    scripts.mkdir(parents=True)
    prebuilt = scripts / "selftest_audio_spike_host.esm.js"
    prebuilt.write_text("// prebuilt\n", encoding="utf-8")
    cache = tmp_path / "logs" / "selftest-cache" / "selftest_audio_spike_host.esm.js"
    err = ensure_spike_bundle(
        bridge=bridge,
        home=tmp_path,
        cache_bundle=cache,
        env={},
    )
    assert err is None
    assert cache.is_file()
    assert cache.read_text(encoding="utf-8").startswith("// prebuilt")


def test_ensure_spike_bundle_refreshes_stale_cache_from_prebuilt(
    tmp_path: Path,
) -> None:
    """In-place zip upgrade keeps logs/; newer prebuilt must replace old cache."""
    import os
    import time

    bridge = tmp_path / "bridge"
    scripts = bridge / "scripts"
    scripts.mkdir(parents=True)
    cache = tmp_path / "logs" / "selftest-cache" / "selftest_audio_spike_host.esm.js"
    cache.parent.mkdir(parents=True)
    cache.write_text("// old-cache\n", encoding="utf-8")
    old_mtime = time.time() - 3600
    os.utime(cache, (old_mtime, old_mtime))
    prebuilt = scripts / "selftest_audio_spike_host.esm.js"
    prebuilt.write_text("// new-prebuilt\n", encoding="utf-8")
    err = ensure_spike_bundle(
        bridge=bridge,
        home=tmp_path,
        cache_bundle=cache,
        env={},
    )
    assert err is None
    assert cache.read_text(encoding="utf-8").startswith("// new-prebuilt")


def test_ensure_spike_bundle_fails_clearly_without_esbuild_or_prebuilt(
    tmp_path: Path,
) -> None:
    bridge = tmp_path / "bridge"
    scripts = bridge / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "selftest_audio_spike_host.mjs").write_text("export {}", encoding="utf-8")
    node = tmp_path / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    cache = tmp_path / "cache" / "bundle.js"
    err = ensure_spike_bundle(
        bridge=bridge,
        home=tmp_path,
        cache_bundle=cache,
        env={},
    )
    assert err is not None
    assert err.exit_code == 2
    assert "esbuild missing" in str(err.raw.get("fatal"))
    assert "hint" in err.raw


def test_run_dual_join_missing_node_no_traceback(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    bridge = tmp_path / "bridge" / "scripts"
    bridge.mkdir(parents=True)
    (bridge / "run_selftest_dual_join.mjs").write_text("// stub\n", encoding="utf-8")
    with patch("jazz_scribe.selftest.dual_join.resolve_node_exe", return_value=None):
        result = run_dual_join(app_home=tmp_path)
    assert result.exit_code == 2
    assert result.ok is False
    assert "Node.js" in str(result.raw.get("fatal"))
    assert "hint" in result.raw


def test_run_dual_join_file_not_found_caught(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    home = tmp_path
    scripts = home / "bridge" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "run_selftest_dual_join.mjs").write_text("// stub\n", encoding="utf-8")
    (scripts / "selftest_audio_spike_host.esm.js").write_text("// ok\n", encoding="utf-8")
    node = home / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    chrome = home / "runtime" / "browser" / "chrome-win" / "chrome.exe"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"MZ")

    with patch(
        "jazz_scribe.selftest.dual_join.subprocess.Popen",
        side_effect=FileNotFoundError(2, "No such file", str(node)),
    ):
        result = run_dual_join(app_home=home)
    assert result.exit_code == 2
    assert "failed to launch dual-join" in str(result.raw.get("fatal"))


def test_self_check_flags_missing_live_bundle_on_portable(tmp_path: Path) -> None:
    from jazz_scribe.self_check import run_self_check

    home = tmp_path / "app"
    home.mkdir()
    (home / "bridge").mkdir()
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    # Mark portable layout
    (home / "runtime" / "python").mkdir(parents=True)
    (home / "runtime" / "python" / "python.exe").write_bytes(b"MZ")
    (home / "models").mkdir()
    (home / "models" / "manifest.json").write_text(
        '{"version":1,"profiles":{"smoke":[]}}', encoding="utf-8"
    )
    with patch(
        "jazz_scribe.asr_deps.looks_like_portable_home", return_value=True
    ), patch(
        "jazz_scribe.asr_deps.faster_whisper_status", return_value=(True, "1.0")
    ):
        result = run_self_check(app_home=home)
    assert result.ok is False
    assert any("selftest_audio_spike_host.esm.js" in f for f in result.failures)
