from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines
from jazz_scribe.transport import encode_pcm_frame


def test_simulator_writes_meeting_artifacts(tmp_path: Path) -> None:
    store = run_fixture_lines(
        build_demo_meeting_lines(),
        meetings_root=tmp_path,
        meeting_id="sim",
        asr=MockAsrEngine(),
        window_seconds=1.0,
    )
    assert store.participants_path.exists()
    assert store.events_path.exists()
    assert store.transcript_jsonl_path.exists()
    assert store.transcript_md_path.exists()
    participants = json.loads(store.participants_path.read_text(encoding="utf-8"))
    assert {p["id"] for p in participants} == {"alice", "bob"}
    bob = next(p for p in participants if p["id"] == "bob")
    assert bob["rejoin_count"] == 1
    md = store.transcript_md_path.read_text(encoding="utf-8")
    assert "Алиса:" in md
    assert "Боб:" in md
    lines = store.transcript_jsonl_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 2


def test_flushed_transcript_survives_crash_mid_run(tmp_path: Path) -> None:
    store_path = tmp_path / "crash"
    store_path.mkdir()
    # Simulate: create store, flush one segment, "crash", then new pipeline appends more.
    from jazz_scribe.meeting_store import MeetingStore

    store = MeetingStore(tmp_path, "crash")
    asr = MockAsrEngine()
    pipeline = MeetingPipeline(store, asr, window_seconds=0.5, names={"alice": "Алиса"})
    # 0.5s window at 16kHz = 16000 bytes
    pcm = b"\x00\x01" * 8000
    pipeline.handle_line(
        encode_pcm_frame(participant_id="alice", seq=0, sample_rate=16000, pcm16_le=pcm)
    )
    flushed = store.transcript_jsonl_path.read_text(encoding="utf-8").strip()
    assert flushed
    # crash: drop pipeline, reopen store and continue
    store2 = MeetingStore(tmp_path, "crash")
    pipeline2 = MeetingPipeline(store2, asr, window_seconds=0.5, names={"alice": "Алиса"})
    pipeline2.handle_line(
        encode_pcm_frame(participant_id="alice", seq=1, sample_rate=16000, pcm16_le=pcm)
    )
    pipeline2.finish()
    all_lines = store2.transcript_jsonl_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(all_lines) >= 2
    assert all_lines[0] == flushed.splitlines()[0]
