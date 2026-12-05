"""Accelerated long-meeting emulator metrics (file growth, RAM, long utterance)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli import main
from jazz_scribe.simulator import build_long_meeting_lines, run_long_meeting_emulation


def test_long_meeting_lines_include_long_utterance_and_span() -> None:
    lines = build_long_meeting_lines(
        speakers=3,
        meeting_minutes=150,
        audio_budget_minutes=0.5,
        long_utterance_seconds=30,
        chunk_seconds=0.5,
    )
    blob = b"".join(lines)
    assert b"long-sim" in blob or b"accelerated" in blob
    assert b"meeting_ended" in blob
    # 30 s @ 16 kHz of 1 s frames → many pcm frames for p0 at the end.
    assert blob.count(b"pcm_frame") >= 30


def test_run_long_meeting_emulation_mock(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_long_meeting_emulation(
        meetings_root=tmp_path,
        meeting_id="long-1",
        asr=asr,
        speakers=3,
        meeting_minutes=150,
        audio_budget_minutes=0.4,
        long_utterance_seconds=28,
        window_seconds=20.0,
        chunk_seconds=0.5,
        max_queued_audio_seconds=120.0,
    )
    assert metrics["mode"] == "long-meeting-emulator"
    assert metrics["meeting_minutes"] == 150
    assert metrics["artifacts_bytes"] is not None and metrics["artifacts_bytes"] > 0
    assert metrics["asr_chunks"] is not None and int(metrics["asr_chunks"]) >= 1
    meta = json.loads((tmp_path / "long-1" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "long-meeting-sim"
    assert meta["events_bytes"] > 0


def test_long_meeting_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "long-meeting-sim",
                "--meetings-root",
                str(tmp_path),
                "--meeting-id",
                "cli-long",
                "--speakers",
                "3",
                "--meeting-minutes",
                "120",
                "--audio-budget-minutes",
                "0.3",
                "--long-utterance-seconds",
                "28",
                "--asr",
                "mock",
            ]
        )
        == 0
    )
    assert (tmp_path / "cli-long" / "run_meta.json").exists()


def test_long_meeting_resume_cli(tmp_path: Path) -> None:
    args = [
        "long-meeting-sim",
        "--meetings-root",
        str(tmp_path),
        "--meeting-id",
        "cli-resume",
        "--speakers",
        "2",
        "--meeting-minutes",
        "60",
        "--audio-budget-minutes",
        "0.2",
        "--long-utterance-seconds",
        "26",
        "--asr",
        "mock",
        "--sync-asr",
    ]
    assert main(args) == 0
    first = (tmp_path / "cli-resume" / "events.jsonl").read_bytes()
    assert main([*args, "--resume"]) == 0
    second = (tmp_path / "cli-resume" / "events.jsonl").read_bytes()
    assert len(second) >= len(first)
    meta = json.loads((tmp_path / "cli-resume" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta.get("resume") is True
