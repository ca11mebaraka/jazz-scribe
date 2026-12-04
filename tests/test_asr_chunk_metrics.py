"""ASR chunk latency / RTF events from the pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


def test_asr_chunk_event_includes_latency_and_rtf(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "metrics-1")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    pipe = MeetingPipeline(store, asr, window_seconds=1.0, asr_profile="fast")
    # 1 second of silence @ 16 kHz mono int16
    pcm = b"\x00\x00" * 16_000
    pipe._transcribe_and_flush(
        AudioSegment(
            participant_id="p1",
            seq_start=1,
            seq_end=1,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    rows = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    chunks = [r for r in rows if r["type"] == "asr_chunk"]
    assert len(chunks) == 1
    detail = chunks[0]["detail"]
    assert detail["engine"] == "mock"
    assert detail["audio_seconds"] == 1.0
    assert detail["latency_ms"] >= 0
    assert detail["rtf"] >= 0
    assert "cpu_seconds" in detail
