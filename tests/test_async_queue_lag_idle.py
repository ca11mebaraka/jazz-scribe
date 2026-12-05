"""Async VAD idle gaps must not inflate max_queue_lag."""

from __future__ import annotations

import json
import time
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


def test_async_idle_gap_not_counted_as_queue_lag(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "idle-lag")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        window_seconds=1.0,
        segment_mode="fixed",
        async_asr=True,
    )
    pcm = b"\x00\x00" * 16_000
    pipe._enqueue_segment(
        AudioSegment(
            participant_id="alice",
            seq_start=0,
            seq_end=0,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    # Wait for first chunk to finish, then idle before second enqueue.
    deadline = time.monotonic() + 2.0
    while pipe._segment_count < 1 and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.25)
    pipe._enqueue_segment(
        AudioSegment(
            participant_id="alice",
            seq_start=1,
            seq_end=1,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["asr_chunks"] == 2
    # True queue wait is near-zero; idle sleep must not become max lag.
    assert meta["max_queue_lag_seconds"] < 0.2
