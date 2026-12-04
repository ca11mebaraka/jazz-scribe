"""Load simulator metrics (M5)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli import main
from jazz_scribe.simulator import build_load_meeting_lines, run_load_simulation


def test_load_lines_scale_with_speakers() -> None:
    small = build_load_meeting_lines(speakers=2, rounds=2, chunk_seconds=0.1)
    large = build_load_meeting_lines(speakers=6, rounds=2, chunk_seconds=0.1)
    assert len(large) > len(small)


def test_run_load_simulation_metrics(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_load_simulation(
        meetings_root=tmp_path,
        meeting_id="load-1",
        asr=asr,
        speakers=4,
        rounds=3,
        window_seconds=0.5,
        chunk_seconds=0.25,
    )
    assert metrics["speakers"] == 4
    assert metrics["segments_flushed"] >= 1
    assert metrics["elapsed_seconds"] >= 0
    assert metrics["audio_seconds"] > 0
    assert (tmp_path / "load-1" / "transcript.md").exists()


def test_load_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "load-sim",
                "--meetings-root",
                str(tmp_path),
                "--meeting-id",
                "cli-load",
                "--speakers",
                "3",
                "--rounds",
                "2",
                "--asr",
                "mock",
            ]
        )
        == 0
    )
    assert (tmp_path / "cli-load" / "run_meta.json").exists()
