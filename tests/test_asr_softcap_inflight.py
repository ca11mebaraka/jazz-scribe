"""Soft-cap must not grow when only in-flight audio holds the budget."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class _BlockingAsr:
    name = "mock"
    model = "block"
    cpu_threads = 1

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
        self.entered.set()
        self.release.wait(timeout=5.0)
        return "ok"


def test_inflight_softcap_drops_incoming_when_queue_empty(tmp_path: Path) -> None:
    asr = _BlockingAsr()
    store = MeetingStore(tmp_path, "cap-inflight")
    pipe = MeetingPipeline(
        store,
        asr,
        async_asr=True,
        max_queued_audio_seconds=0.6,  # first 0.5s segment fills most of budget
        auto_defer_asr=False,
        asr_timeout_seconds=0,
    )
    pcm = b"\x00\x01" * 8_000  # 0.5 s
    pipe._enqueue_segment(AudioSegment("p0", 0, 0, 16_000, pcm))
    assert asr.entered.wait(timeout=2.0)
    # Queue empty, but in-flight holds ~0.5s; further enqueues must not unbounded-grow.
    for i in range(1, 6):
        pipe._enqueue_segment(AudioSegment("p0", i, i, 16_000, pcm))
    snap = pipe.metrics_snapshot()
    assert snap["overflow_drop_count"] >= 1
    assert snap["queued_audio_seconds"] <= 0.6 + 1e-6
    asr.release.set()
    pipe.finish()
    rows = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(r["type"] == "asr_queue_overflow" for r in rows)
