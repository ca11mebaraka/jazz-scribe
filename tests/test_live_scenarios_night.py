"""Night live/bridge scenarios (mock-only): auth refresh, 3h soak, dual-join, host close."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.chaos_soak import (
    run_auth_refresh_scenario,
    run_chaos_soak,
    run_dual_session_race,
    run_host_close_scenario,
    run_long_meeting_scenario,
    run_network_drop_scenario,
)
from jazz_scribe.disk_util import rotate_log_file


def test_auth_refresh_preserves_transcript(tmp_path: Path) -> None:
    report = run_auth_refresh_scenario(meetings_root=tmp_path)
    assert report["ok"], report.get("failures")
    assert report["transcript_before"] >= 1
    assert report["transcript_after"] >= report["transcript_before"]
    assert report["checks"]["transcript_preserved"]
    assert report["checks"]["no_duplicate_utterances"]
    assert report["checks"]["protocol_assembled"]
    events = (tmp_path / "auth-refresh" / "events.jsonl").read_text(encoding="utf-8")
    assert "auth_failed" in events or "token_expired" in events
    assert "bridge_reconnected" in events
    assert '"resumed": true' in events or '"resumed":true' in events


def test_long_meeting_3h_accelerated_metrics(tmp_path: Path) -> None:
    report = run_long_meeting_scenario(
        meetings_root=tmp_path,
        hours=3.0,
        ci_short=False,
    )
    assert report["ok"], report.get("failures")
    assert report["hours"] == 3.0
    assert report["checks"]["rss_bounded"]
    assert report["checks"]["artifacts_bounded"]
    assert report["checks"]["log_rotated"]
    assert isinstance(report["artifact_bytes"], int)
    assert report["artifact_bytes"] > 0
    assert report["artifact_bytes"] <= report["artifact_cap_bytes"]
    # Soft growth: mock ASR should not balloon RSS across accelerated 3h.
    growth = report.get("rss_growth_mb")
    if growth is not None:
        assert growth < 512.0, growth
    store = tmp_path / "long-meeting-3h"
    assert (store / "chaos_report.json").is_file()
    assert (store / "bridge.log.1").is_file() or any(store.glob("bridge.log.*"))


def test_dual_session_no_cross_write_or_double_record(tmp_path: Path) -> None:
    report = run_dual_session_race(meetings_root=tmp_path)
    assert report["ok"], report.get("failures")
    assert report["checks"]["no_cross_meeting_leak"]
    assert report["checks"]["no_double_wav_writer_race"]
    assert report["checks"]["shared_folder_dedupe"]
    a = tmp_path / "dual-a"
    b = tmp_path / "dual-b"
    assert a.is_dir() and b.is_dir()
    # Distinct meeting folders must not share transcript lines.
    ta = (a / "transcript.jsonl").read_text(encoding="utf-8")
    tb = (b / "transcript.jsonl").read_text(encoding="utf-8")
    assert "dual-a-marker" in ta
    assert "dual-b-marker" not in ta
    assert "dual-b-marker" in tb
    assert "dual-a-marker" not in tb


def test_network_drop_keeps_transcript_on_cyrillic_root(tmp_path: Path) -> None:
    """Обрыв сети не стирает уже записанные реплики; путь с кириллицей и пробелом."""
    root = tmp_path / "Документы Jazz"
    root.mkdir()
    report = run_network_drop_scenario(meetings_root=root)
    assert report["ok"], report.get("failures")
    assert report["transcript_before"] >= 1
    assert report["transcript_after"] >= report["transcript_before"]
    assert report["checks"]["transcript_preserved"]
    assert report["checks"]["protocol_assembled"]
    assert report["recording_state"] == "left"
    folder = root / "network-drop"
    events = (folder / "events.jsonl").read_text(encoding="utf-8")
    assert "network_drop" in events
    assert "bridge_reconnected" in events
    protocol = (folder / "protocol.md").read_text(encoding="utf-8")
    assert "## Решения" in protocol
    assert "## Договорённости" in protocol
    transcript = (folder / "transcript.md").read_text(encoding="utf-8")
    assert "Анна" in transcript or "Анна" in events


def test_host_close_finishes_cleanly(tmp_path: Path) -> None:
    report = run_host_close_scenario(meetings_root=tmp_path)
    assert report["ok"], report.get("failures")
    assert report["checks"]["host_close_finish"]
    assert report["checks"]["protocol_assembled"]
    assert report["checks"]["no_hung_asr_workers"]
    assert report["recording_state"] == "left"
    meta = json.loads((tmp_path / "host-close" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta.get("asr_chunks", 0) >= 1
    events = (tmp_path / "host-close" / "events.jsonl").read_text(encoding="utf-8")
    assert "meeting_ended" in events


def test_chaos_soak_includes_new_kinds(tmp_path: Path) -> None:
    report = run_chaos_soak(
        meetings_root=tmp_path,
        seed=101,
        hours=0.05,
        ci_short=True,
    )
    assert report["ok"], report.get("failures")
    kinds = set(report.get("chaos_kinds") or [])
    # With enough slots, at least one of the new kinds should appear across a short run
    # that schedules the full CHAOS_KINDS set.
    assert kinds & {"auth_refresh", "host_close", "network_drop"}


def test_rotate_log_still_works_under_meeting_dir(tmp_path: Path) -> None:
    log = tmp_path / "meetings" / "m1" / "bridge.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"x" * 4096)
    assert rotate_log_file(log, max_bytes=1024, backups=2) is True
    assert (tmp_path / "meetings" / "m1" / "bridge.log.1").is_file()
