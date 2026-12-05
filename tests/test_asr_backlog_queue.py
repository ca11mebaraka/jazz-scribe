"""Async ASR backlog must not drop enqueued audio under lag."""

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
        time.sleep(0.05)
        return super().transcribe(segment)


def test_async_queue_processes_all_segments(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "backlog-1")
    store.write_meta({"source": "test"})
    asr = SlowMock()
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="fast",
        segment_mode="fixed",
        async_asr=True,
    )
    pcm = b"\x00\x00" * 8_000  # 0.5s — still above mock empty threshold
    for i in range(5):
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
    chunks = [r for r in rows if r["type"] == "asr_chunk"]
    assert len(chunks) == 5
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["lost_audio_seconds"] == 0.0
    assert meta["asr_chunks"] == 5
