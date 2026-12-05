"""Async VAD idle gaps must not inflate max_queue_lag."""

from __future__ import annotations

import json
import time
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


def _wait_worker_idle(pipe: MeetingPipeline, *, min_chunks: int, timeout: float = 2.0) -> None:
    """Block until async worker finished at least min_chunks and the queue is empty."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with pipe._lock:
            done = pipe._segment_count >= min_chunks and pipe._queue_depth == 0
        if done:
            return
        time.sleep(0.01)
    with pipe._lock:
        chunks = pipe._segment_count
        depth = pipe._queue_depth
    raise AssertionError(
        f"pipeline did not drain (chunks={chunks}, queue_depth={depth}, need>={min_chunks})"
    )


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
    # Wait until the worker is truly idle, then leave a large intentional gap.
    # Idle must stay well above Windows CI scheduling jitter (~0.4s observed)
    # while still failing if the gap were wrongly recorded as queue lag.
    idle_s = 1.0
    _wait_worker_idle(pipe, min_chunks=1)
    time.sleep(idle_s)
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
    assert meta["max_queue_lag_seconds"] < idle_s * 0.5
