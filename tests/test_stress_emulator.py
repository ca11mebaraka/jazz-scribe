"""Stress emulator without SaluteJazz: RAM peak, lag, multi-speaker overlap."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli import main
from jazz_scribe.simulator import (
    build_stress_meeting_lines,
    run_load_simulation,
    run_stress_simulation,
)


def test_stress_lines_include_edge_cases() -> None:
    lines = build_stress_meeting_lines(
        speakers=3,
        duration_minutes=0.2,
        chunk_seconds=0.25,
        include_empty_tracks=True,
        unusual_rate_frames=True,
        include_rejoin=True,
    )
    assert len(lines) > 10
    blob = b"".join(lines)
    assert b"participant_left" in blob
    assert b'"sample_rate":48000' in blob


def test_run_stress_simulation_metrics(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_stress_simulation(
        meetings_root=tmp_path,
        meeting_id="stress-1",
        asr=asr,
        speakers=3,
        duration_minutes=0.15,
        chunk_seconds=0.25,
        window_seconds=0.5,
        max_queued_audio_seconds=30.0,
    )
    assert metrics["mode"] == "stress-emulator"
    assert metrics["speakers"] == 3
    assert metrics["asr_chunks"] is not None
    assert metrics["ingest_latency_p95_ms"] is not None
    # Peak RSS may be None on exotic platforms, but on Linux CI it should be set.
    assert "peak_rss_mb" in metrics
    meta = json.loads((tmp_path / "stress-1" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "stress-sim"


def test_load_sim_measure_ram(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_load_simulation(
        meetings_root=tmp_path,
        meeting_id="load-ram",
        asr=asr,
        speakers=3,
        rounds=2,
        chunk_seconds=0.25,
        measure_ram=True,
        async_asr=True,
    )
    assert metrics["speakers"] == 3
    assert "peak_rss_mb" in metrics


def test_stress_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "stress-sim",
                "--meetings-root",
                str(tmp_path),
                "--meeting-id",
                "cli-stress",
                "--speakers",
                "3",
                "--duration-minutes",
                "0.1",
                "--chunk-seconds",
                "0.25",
                "--asr",
                "mock",
            ]
        )
        == 0
    )
    assert (tmp_path / "cli-stress" / "run_meta.json").exists()
