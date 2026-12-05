"""Queue overflow drops oldest backlog and records lost audio + RU hint."""

from __future__ import annotations

import json
import time
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class SlowMock(MockAsrEngine):
    def transcribe(self, segment: AudioSegment) -> str:
        time.sleep(0.08)
        return super().transcribe(segment)


def test_queue_overflow_drops_oldest_and_keeps_newer(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "overflow-1")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(
        store,
        SlowMock(),
        window_seconds=1.0,
        asr_profile="fast",
        segment_mode="fixed",
        async_asr=True,
        max_queued_audio_seconds=1.0,  # ~2 × 0.5s segments fit
    )
    pcm = b"\x00\x00" * 8_000  # 0.5 s each
    for i in range(8):
        pipe._enqueue_segment(
            AudioSegment(
                participant_id="alice",
                seq_start=i,
                seq_end=i,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    pipe.finish()
    rows = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    overflows = [r for r in rows if r["type"] == "asr_queue_overflow"]
    assert overflows, "expected at least one overflow event"
    assert overflows[0]["detail"]["code"] == "asr_queue_overflow"
    assert "fast" in overflows[0]["detail"]["hint"].lower() or "ASR" in overflows[0]["detail"][
        "hint"
    ]
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["overflow_drop_count"] >= 1
    assert meta["lost_audio_seconds"] > 0
    # Newer segments still processed (not a total stall).
    assert meta["asr_chunks"] >= 1


def test_empty_pcm_segment_skipped(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "empty-pcm")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(store, MockAsrEngine(), async_asr=True)
    pipe._enqueue_segment(
        AudioSegment(
            participant_id="alice",
            seq_start=0,
            seq_end=0,
            sample_rate=16_000,
            pcm16_le=b"",
        )
    )
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["asr_chunks"] == 0
    assert meta["asr_errors"] == 0
