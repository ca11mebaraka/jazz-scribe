"""Dual-join timeout handling, artifacts, and configurable deadline."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from jazz_scribe.selftest.dual_join import (
    decode_subprocess_bytes,
    kill_process_tree,
    resolve_dual_join_timeout_s,
    run_dual_join,
    run_node_dual_join_process,
)
from jazz_scribe.selftest.live import live_timeout_s
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME


def _portable_home(tmp_path: Path) -> Path:
    home = tmp_path
    scripts = home / "bridge" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "run_selftest_dual_join.mjs").write_text("// stub\n", encoding="utf-8")
    (scripts / "selftest_audio_spike_host.esm.js").write_text("// ok\n", encoding="utf-8")
    node = home / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    chrome = home / "runtime" / "browser" / "chromium-1000" / "chrome-win" / "chrome.exe"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"MZ")
    return home


def test_resolve_timeout_env_and_clamp(monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    monkeypatch.delenv("SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    assert resolve_dual_join_timeout_s(None) == 180.0
    assert resolve_dual_join_timeout_s(10) == 30.0  # floor
    assert resolve_dual_join_timeout_s(5000) == 900.0  # ceiling
    monkeypatch.setenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", "240")
    assert resolve_dual_join_timeout_s(None) == 240.0
    assert resolve_dual_join_timeout_s(100) == 100.0  # explicit wins


def test_live_timeout_override_and_env(monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    assert live_timeout_s(5_000) == 120.0
    assert live_timeout_s(5_000, override_s=200) == 200.0
    monkeypatch.setenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", "333")
    assert live_timeout_s(5_000) == 333.0


def test_live_timeout_env_beats_playlist_default(monkeypatch) -> None:
    """Env timeout must beat playlist-based default (live loads .env first)."""
    monkeypatch.delenv("SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    monkeypatch.setenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", "277")
    assert live_timeout_s(5_000) == 277.0


def test_run_dual_join_timeout_writes_artifacts_and_hint(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    # Simulate a leftover live-bridge dwell; dual-join must override it.
    monkeypatch.setenv("JAZZ_BRIDGE_DWELL_MS", "900000")
    home = _portable_home(tmp_path)
    art = home / "meetings" / "selftest-out"
    seen_env: dict[str, str] = {}

    def _fake_run(**kwargs):  # noqa: ANN003
        nonlocal seen_env
        seen_env = dict(kwargs["env"])
        art_dir = kwargs["artifacts_dir"]
        assert art_dir is not None
        (art_dir / "dual-join-stderr.txt").write_text(
            "stage:browser_launch\nstage:create_room_wait\nhung here\n",
            encoding="utf-8",
        )
        (art_dir / "dual-join-stdout.txt").write_text("", encoding="utf-8")
        return -9, "", "stage:browser_launch\nhung here\n", True

    with patch(
        "jazz_scribe.selftest.dual_join.run_node_dual_join_process",
        side_effect=_fake_run,
    ):
        result = run_dual_join(app_home=home, timeout_s=12, artifacts_dir=art)

    assert result.ok is False
    assert result.exit_code == 2
    assert result.raw.get("timed_out") is True
    assert "timed out" in str(result.raw.get("fatal")).lower()
    assert "hint" in result.raw
    assert "stderr_tail" in result.raw
    assert "hung here" in str(result.raw.get("stderr_tail"))
    assert (art / "dual-join-stderr.txt").is_file()
    assert seen_env.get("JAZZ_BRIDGE_DWELL_MS") == "1"
    assert seen_env.get("JAZZ_SELFTEST_MODE") == "dual-join"
    result_json = seen_env.get("SELFTEST_RESULT_JSON", "")
    assert result_json.endswith("dual-join-node-result.json")
    # Absolute path so Node (cwd=bridge/) does not write under bridge/meetings/.
    assert Path(result_json).is_absolute()


def test_run_dual_join_relative_artifacts_env_is_absolute(
    tmp_path: Path, monkeypatch
) -> None:
    """CLI default meetings/selftest-live-<ts> is relative; Node cwd is bridge/."""
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    home = _portable_home(tmp_path)
    # Mimic cli.py: Path("meetings") / f"selftest-live-…"
    rel_art = Path("meetings") / "selftest-live-relative"
    seen_env: dict[str, str] = {}

    def _fake_run(**kwargs):  # noqa: ANN003
        nonlocal seen_env
        seen_env = dict(kwargs["env"])
        return 0, json.dumps({"ok": True, "participants": []}), "", False

    # Run from tmp_path so relative resolve is controlled.
    monkeypatch.chdir(tmp_path)
    with patch(
        "jazz_scribe.selftest.dual_join.run_node_dual_join_process",
        side_effect=_fake_run,
    ):
        run_dual_join(app_home=home, timeout_s=12, artifacts_dir=rel_art)

    result_json = Path(seen_env["SELFTEST_RESULT_JSON"])
    assert result_json.is_absolute()
    assert result_json == (tmp_path / rel_art / "dual-join-node-result.json").resolve()
    # Must not resolve under bridge/meetings (the Windows ENOENT failure mode).
    bridge_wrong = (home / "bridge" / "meetings" / "selftest-live-relative").resolve()
    assert result_json.parent != bridge_wrong


def test_run_dual_join_timeout_recovers_early_result_file(tmp_path: Path, monkeypatch) -> None:
    """v0.1.15 hang: empty stdout but Node may have written result before leave."""
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    home = _portable_home(tmp_path)
    art = home / "meetings" / "selftest-out"

    def _fake_run(**kwargs):  # noqa: ANN003
        art_dir = kwargs["artifacts_dir"]
        payload = {
            "ok": True,
            "mode": "dual-join",
            "participants": [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            "room_created": True,
            "spikeOk": True,
            "emittedEarly": True,
        }
        (art_dir / "dual-join-node-result.json").write_text(json.dumps(payload), encoding="utf-8")
        (art_dir / "dual-join-stderr.txt").write_text(
            "stage:same_room check speaker_ok=true scribe_ok=true remote_tracks=1\n",
            encoding="utf-8",
        )
        (art_dir / "dual-join-stdout.txt").write_text("", encoding="utf-8")
        return -9, "", "stage:same_room\n", True

    with patch(
        "jazz_scribe.selftest.dual_join.run_node_dual_join_process",
        side_effect=_fake_run,
    ):
        result = run_dual_join(app_home=home, timeout_s=12, artifacts_dir=art)

    assert result.ok is True
    assert result.raw.get("recovered_from_result_file") is True
    assert result.raw.get("timed_out") is True
    assert result.exit_code == 0
    assert SPEAKER_DISPLAY_NAME in result.roster_names


def test_run_node_process_survives_binary_0x93(tmp_path: Path) -> None:
    art = tmp_path / "art"
    art.mkdir()
    # Emit invalid UTF-8 (0x93) then exit — reader must not die / hang.
    code = (
        "import sys\n"
        "sys.stderr.buffer.write(b'stage:same_room\\n' + bytes([0x93]) + b'\\n')\n"
        "sys.stderr.buffer.flush()\n"
        'sys.stdout.buffer.write(b\'{"ok": false, "fatal": "probe"}\\n\')\n'
        "sys.stdout.buffer.flush()\n"
    )
    rc, stdout, stderr, timed_out = run_node_dual_join_process(
        cmd=["python3", "-c", code],
        cwd=tmp_path,
        env={},
        timeout_s=10.0,
        artifacts_dir=art,
    )
    assert timed_out is False
    assert rc == 0
    assert "stage:same_room" in stderr
    assert "probe" in stdout
    # Replacement char for the bad byte (reader must not raise).
    assert "\ufffd" in decode_subprocess_bytes(bytes([0x93]))


def test_run_dual_join_missing_chromium_clear_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    monkeypatch.delenv("PLAYWRIGHT_CHROMIUM", raising=False)
    monkeypatch.delenv("CHROME_PATH", raising=False)
    monkeypatch.delenv("PLAYWRIGHT_CHROME_EXECUTABLE_PATH", raising=False)
    home = tmp_path
    scripts = home / "bridge" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "run_selftest_dual_join.mjs").write_text("// stub\n", encoding="utf-8")
    (scripts / "selftest_audio_spike_host.esm.js").write_text("// ok\n", encoding="utf-8")
    node = home / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"MZ")
    (home / "runtime" / "browser").mkdir(parents=True)
    result = run_dual_join(app_home=home)
    assert result.exit_code == 2
    assert "Chromium not found" in str(result.raw.get("fatal"))
    assert "hint" in result.raw


def test_run_node_process_timeout_kills_tree(tmp_path: Path) -> None:
    art = tmp_path / "art"
    art.mkdir()
    # Sleep longer than timeout; must be killed cleanly.
    code, stdout, stderr, timed_out = run_node_dual_join_process(
        cmd=["python3", "-c", "import time; print('hi', flush=True); time.sleep(30)"],
        cwd=tmp_path,
        env={},
        timeout_s=1.0,
        artifacts_dir=art,
    )
    assert timed_out is True
    assert code == -9
    assert (art / "dual-join-timeout.json").is_file()
    meta = json.loads((art / "dual-join-timeout.json").read_text(encoding="utf-8"))
    assert meta["timed_out"] is True
    # stdout may or may not have flushed "hi" depending on scheduling
    assert (art / "dual-join-stdout.txt").is_file()


def test_kill_process_tree_noop_for_bad_pid() -> None:
    kill_process_tree(-1)
    kill_process_tree(0)


def test_run_dual_join_popen_file_not_found(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    home = _portable_home(tmp_path)

    with patch(
        "jazz_scribe.selftest.dual_join.subprocess.Popen",
        side_effect=FileNotFoundError(2, "No such file", "node"),
    ):
        result = run_dual_join(app_home=home, artifacts_dir=tmp_path / "out")
    assert result.exit_code == 2
    assert "failed to launch dual-join" in str(result.raw.get("fatal"))
