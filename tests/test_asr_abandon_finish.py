"""ASR timeout abandon serialization + finish() join when worker still alive."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class _HangThenOkAsr:
    """First call hangs until released; concurrent second call would race without lock."""

    name = "mock"
    model = "hang"
    cpu_threads = 1

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.concurrent = 0
        self.max_concurrent = 0
        self._lock = threading.Lock()
        self.calls = 0

    def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
        with self._lock:
            self.concurrent += 1
            self.max_concurrent = max(self.max_concurrent, self.concurrent)
            self.calls += 1
            call_n = self.calls
        self.started.set()
        try:
            if call_n == 1:
                self.release.wait(timeout=5.0)
            return f"ok-{call_n}"
        finally:
            with self._lock:
                self.concurrent -= 1


def _pcm() -> bytes:
    return b"\x00\x01" * 8_000


def test_asr_timeout_serializes_engine_no_concurrent_transcribe(tmp_path: Path) -> None:
    asr = _HangThenOkAsr()
    store = MeetingStore(tmp_path, "asr-ser")
    pipe = MeetingPipeline(
        store,
        asr,
        async_asr=True,
        asr_timeout_seconds=0.05,
        max_queued_audio_seconds=30.0,
        auto_defer_asr=False,
    )
    pipe._enqueue_segment(AudioSegment("p0", 0, 0, 16_000, _pcm()))
    assert asr.started.wait(timeout=2.0)
    # Second segment while first hang is abandoned after timeout.
    pipe._enqueue_segment(AudioSegment("p0", 1, 1, 16_000, _pcm()))
    # Give worker time to attempt second call (must wait on engine lock).
    time.sleep(0.25)
    asr.release.set()
    pipe.finish()
    assert asr.max_concurrent == 1
    assert pipe.metrics_snapshot()["asr_timeouts"] >= 1


def test_finish_skips_catchup_when_asr_worker_still_alive(
    tmp_path: Path, monkeypatch
) -> None:
    class Slow:
        name = "mock"
        model = "slow"
        cpu_threads = 1

        def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
            time.sleep(2.0)
            return "late"

    store = MeetingStore(tmp_path, "fin-alive")
    pipe = MeetingPipeline(
        store,
        Slow(),
        async_asr=True,
        asr_timeout_seconds=0,  # no per-segment watchdog
        auto_defer_asr=False,
    )
    pipe._enqueue_segment(AudioSegment("p0", 0, 0, 16_000, _pcm()))
    time.sleep(0.05)  # let worker pick up the segment
    assert pipe._worker is not None
    real_join = pipe._worker.join

    def _short_join(timeout=None):  # noqa: ANN001
        return real_join(timeout=0.05)

    monkeypatch.setattr(pipe._worker, "join", _short_join)
    t0 = time.monotonic()
    pipe.finish()
    assert time.monotonic() - t0 < 1.5
    snap = pipe.metrics_snapshot()
    assert snap.get("asr_worker_abandoned") is True
    assert pipe._worker.is_alive()
