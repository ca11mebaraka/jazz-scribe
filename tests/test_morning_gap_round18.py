"""Windows console close must save audio without waiting out the ASR queue."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from jazz_scribe.audio_io import read_pcm16_wav
from jazz_scribe.console_stop import (
    console_ctrl_handled,
    emergency_flush,
    install_windows_console_close,
)
from jazz_scribe.live import _finish_unless_console_closed
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class _HangAsr:
    name = "mock"
    model = "hang"
    cpu_threads = 1

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
        self.started.set()
        self.release.wait(timeout=30.0)
        return "late"


def _open_speech(pipe: MeetingPipeline) -> None:
    """0.5 s of loud 20 ms frames. Silence never arrives, so VAD stays open."""
    frame = b"\x00\x40" * 320
    for seq in range(25):
        pipe.segmenter.push("анна", seq, 16_000, frame)


def test_console_close_saves_open_utterance_without_waiting_for_asr(
    tmp_path: Path,
) -> None:
    asr = _HangAsr()
    store = MeetingStore(tmp_path / "Иван Петров", "окно")
    pipe = MeetingPipeline(
        store,
        asr,
        async_asr=True,
        asr_timeout_seconds=0,
        auto_defer_asr=False,
    )
    pipe._enqueue_segment(AudioSegment("анна", 0, 0, 16_000, b"\x00\x40" * 1600))
    assert asr.started.wait(timeout=2.0)
    _open_speech(pipe)
    wrote: list[str] = []

    def _protocol(store_arg: MeetingStore, *, provider: str) -> None:
        wrote.append(provider)
        store_arg.protocol_md_path.write_text("протокол закрытия\n", encoding="utf-8")

    t0 = time.monotonic()
    emergency_flush(pipe, store, _protocol, provider="none")
    elapsed = time.monotonic() - t0
    try:
        assert elapsed < 2.0
        assert asr.started.is_set()
        assert not asr.release.is_set()
        wav = store.path / "recordings" / "анна.wav"
        pcm, rate = read_pcm16_wav(wav)
        assert rate == 16_000
        assert len(pcm) >= 16_000
        assert wrote == ["none"]
        assert "протокол" in store.protocol_md_path.read_text(encoding="utf-8")
        # Flush must not have waited out the hung transcribe.
        assert pipe._worker is not None and pipe._worker.is_alive()
        # Sentinel is queued so the worker can exit once this utterance returns.
        assert pipe._q.qsize() >= 1
    finally:
        asr.release.set()
        assert pipe._worker is not None
        pipe._worker.join(timeout=2.0)
        assert not pipe._worker.is_alive()


def test_slow_protocol_does_not_blow_the_close_budget(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "slow-proto")

    class Idle:
        name = "mock"
        model = "idle"
        cpu_threads = 1

        def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
            return "ok"

    pipe = MeetingPipeline(store, Idle(), async_asr=False)
    _open_speech(pipe)

    def _slow(store_arg: MeetingStore, *, provider: str) -> None:  # noqa: ARG001
        time.sleep(30.0)

    t0 = time.monotonic()
    emergency_flush(pipe, store, _slow, budget_s=0.3)
    assert time.monotonic() - t0 < 1.5
    wav = store.path / "recordings" / "анна.wav"
    pcm, _rate = read_pcm16_wav(wav)
    assert len(pcm) >= 16_000


def test_ctrl_c_is_not_handled_as_console_close() -> None:
    called: list[int] = []

    def _on_close() -> None:
        called.append(1)

    assert console_ctrl_handled(0, _on_close) is False
    assert console_ctrl_handled(1, _on_close) is False
    assert called == []
    assert console_ctrl_handled(2, _on_close) is True
    assert console_ctrl_handled(5, _on_close) is True
    assert called == [1, 1]


def test_finish_skips_asr_drain_after_console_close() -> None:
    class _Pipe:
        def __init__(self) -> None:
            self.finished = False

        def finish(self) -> None:
            self.finished = True
            time.sleep(10.0)

    closed = threading.Event()
    closed.set()
    pipe = _Pipe()
    t0 = time.monotonic()
    _finish_unless_console_closed(pipe, closed)
    assert time.monotonic() - t0 < 0.5
    assert pipe.finished is False

    open_flag = threading.Event()
    other = _Pipe()
    # Don't call the sleeping finish: prove the flag-clear path reaches it
    # by replacing finish with a marker.
    other.finish = lambda: setattr(other, "finished", True)  # type: ignore[method-assign]
    _finish_unless_console_closed(other, open_flag)
    assert other.finished is True


def test_install_console_close_is_a_noop_off_windows() -> None:
    uninstall = install_windows_console_close(lambda: None)
    uninstall()
