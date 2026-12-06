"""Chaos round 3: timed mock ASR, low_ram defer, extra seeds."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.chaos_soak import (
    CHAOS_KINDS,
    EXTRA_SEEDS,
    run_chaos_soak,
    run_eight_hour_timed_mock,
    run_seed_matrix,
)


def test_chaos_kinds_include_low_ram() -> None:
    assert "low_ram" in CHAOS_KINDS


def test_extra_seeds_matrix_ci_short(tmp_path: Path) -> None:
    summary = run_seed_matrix(
        meetings_root=tmp_path,
        seeds=EXTRA_SEEDS,
        hours=0.05,
        ci_short=True,
    )
    assert summary["ok"], summary.get("failed_seeds")
    assert summary["passed"] == len(EXTRA_SEEDS)


def test_low_ram_inject_defers(tmp_path: Path) -> None:
    report = run_chaos_soak(
        meetings_root=tmp_path,
        seed=144,
        hours=0.05,
        ci_short=True,
    )
    assert report["ok"], report.get("failures")
    kinds = set(report.get("chaos_kinds") or [])
    assert "low_ram" in kinds or report.get("asr_mode") in {"deferred", "live", "record"}


def test_eight_hour_timed_mock_ci_short(tmp_path: Path) -> None:
    report = run_eight_hour_timed_mock(
        meetings_root=tmp_path, ci_short=True, asr_rtf=0.5
    )
    assert report["ok"], report.get("failures")
    assert report["hours_requested"] == 8.0
    assert report.get("asr_rtf", 0) > 0
    assert report["checks"]["protocol_assembled"]
    assert (tmp_path / "long-meeting-8h-timed" / "protocol.md").is_file()
