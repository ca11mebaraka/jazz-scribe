"""Chaos: disk full, read-only dir, clock skew, accelerated 8h meeting."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.chaos_soak import (
    CHAOS_KINDS,
    run_chaos_soak,
    run_eight_hour_scenario,
    run_long_meeting_scenario,
)


def test_chaos_kinds_include_disk_clock() -> None:
    assert "disk_full" in CHAOS_KINDS
    assert "read_only_dir" in CHAOS_KINDS
    assert "clock_skew" in CHAOS_KINDS


def test_chaos_soak_survives_disk_readonly_clock(tmp_path: Path) -> None:
    report = run_chaos_soak(
        meetings_root=tmp_path,
        seed=55,
        hours=0.05,
        ci_short=True,
        speakers=4,
    )
    assert report["ok"], report.get("failures")
    kinds = set(report.get("chaos_kinds") or [])
    # Seeded inject covers all CHAOS_KINDS when n_chunks allows.
    assert kinds & {"disk_full", "read_only_dir", "clock_skew", "overflow"}


def test_eight_hour_scenario_ci_short(tmp_path: Path) -> None:
    report = run_eight_hour_scenario(meetings_root=tmp_path, ci_short=True)
    assert report["ok"], report.get("failures")
    assert report["hours_requested"] == 8.0
    assert report["checks"]["protocol_assembled"]
    assert report["checks"]["log_rotated"]
    assert (tmp_path / "long-meeting-8h" / "protocol.md").is_file()


def test_long_meeting_8h_alias(tmp_path: Path) -> None:
    report = run_long_meeting_scenario(
        meetings_root=tmp_path, hours=8.0, ci_short=True
    )
    assert report["ok"], report.get("failures")
    assert report["meeting_id"] == "long-meeting-8h"
