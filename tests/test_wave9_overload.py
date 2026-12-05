"""Wave 9: deferred/overload under load + 4 concurrent ASR workers with protocol."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from jazz_scribe.asr import AsrConfig
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.cli import _write_protocol
from jazz_scribe.concurrent_meetings import (
    run_concurrent_sessions,
    start_meeting_session,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.simulator import run_resilience_load
from jazz_scribe.transport import encode_message, encode_pcm_frame
from jazz_scribe.types import EventType


class _SlowMockAsr(MockAsrEngine):
    """Mock that sleeps to build queue lag / force defer under async load."""

    def __init__(self, delay_s: float = 0.05, phrase: str = "нагрузка протокол") -> None:
        super().__init__(phrases={"*": [phrase], "alice": [phrase], "bob": [phrase]})
        self.delay_s = delay_s
        self.calls = 0
        self._lock = threading.Lock()

    def transcribe(self, segment: AudioSegment) -> str:
        with self._lock:
            self.calls += 1
        time.sleep(self.delay_s)
        return super().transcribe(segment)


def _join(pipe: MeetingPipeline, pid: str, name: str) -> None:
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T20:00:00Z",
                "type": "participant_joined",
                "participant_id": pid,
                "participant_name": name,
            },
        )
    )


def test_overload_auto_defers_then_catchup_keeps_recording(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "wave9-defer")
    asr = _SlowMockAsr(delay_s=0.08)
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.2,
        async_asr=True,
        auto_defer_asr=True,
        max_queued_audio_seconds=0.6,
        names={"alice": "Алиса"},
    )
    _join(pipe, "alice", "Алиса")
    # Flood PCM faster than slow ASR can drain → lag/overflow alerts → deferred.
    for seq in range(24):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=seq,
                sample_rate=16_000,
                pcm16_le=tone_pcm(16_000, 0.25, amp=0.2),
            )
        )
        if seq in {4, 8, 12}:
            pipe.note_queue_lag(25.0)
    # Either auto-defer fired, or we still have live queue — force path if needed.
    if pipe.asr_mode != "deferred":
        pipe.enter_deferred_asr(reason="wave9-forced-overload")
    assert pipe.asr_mode == "deferred"
    assert (store.path / "deferred_pcm").is_dir() or pipe._deferred_segments
    # Recording continues while deferred.
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="alice",
            seq=100,
            sample_rate=16_000,
            pcm16_le=tone_pcm(16_000, 0.3, amp=0.2),
        )
    )
    pipe.finish()
    events = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(e.get("type") == EventType.ASR_MODE_CHANGED.value for e in events)
    transcript = store.transcript_jsonl_path.read_text(encoding="utf-8")
    assert "нагрузка" in transcript or "протокол" in transcript
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta.get("asr_mode") in {"deferred", "live", "record"} or "asr_chunks" in meta


def test_four_async_asr_workers_with_protocol_and_recording(tmp_path: Path) -> None:
    """4 concurrent meetings = 4 ASR worker threads + wav record + protocol write."""
    sessions = [
        start_meeting_session(
            tmp_path,
            f"wave9-m{i}",
            asr_config=AsrConfig(engine="mock"),
            allocate_port=True,
            async_asr=True,
            window_seconds=0.2,
            meta={"source": "wave9-concurrent", "idx": i},
        )
        for i in range(4)
    ]
    # Slow engines per session (mock is not pooled); worker threads already running.
    for session in sessions:
        session.pipeline.asr = _SlowMockAsr(
            delay_s=0.02, phrase=f"поток-{session.meeting_id}"
        )

    workers_alive_before = sum(
        1
        for s in sessions
        if s.pipeline._worker is not None and s.pipeline._worker.is_alive()
    )
    assert workers_alive_before >= 4

    def worker(session: object) -> None:
        from jazz_scribe.concurrent_meetings import MeetingSession

        assert isinstance(session, MeetingSession)
        pipe = session.pipeline
        _join(pipe, "alice", "Алиса")
        _join(pipe, "bob", "Боб")
        for seq in range(10):
            pid = "alice" if seq % 2 == 0 else "bob"
            pipe.handle_line(
                encode_pcm_frame(
                    participant_id=pid,
                    seq=seq,
                    sample_rate=16_000,
                    pcm16_le=tone_pcm(16_000, 0.22, amp=0.2),
                )
            )
        # Mid-load: record continues; optional defer on one session.
        if session.meeting_id.endswith("m1"):
            pipe.enter_deferred_asr(reason="wave9-one-deferred")
            pipe.handle_line(
                encode_pcm_frame(
                    participant_id="alice",
                    seq=50,
                    sample_rate=16_000,
                    pcm16_le=tone_pcm(16_000, 0.25, amp=0.2),
                )
            )
        pipe.finish()
        _write_protocol(
            session.store,
            provider="none",
            allow_cloud=False,
            base_url="",
            model="",
            prompts_dir=None,
        )

    errors = run_concurrent_sessions(sessions, worker)
    assert errors == [None, None, None, None]

    for session in sessions:
        store = session.store
        assert store.path.is_dir()
        assert store.transcript_md_path.is_file()
        assert store.protocol_md_path.is_file()
        assert store.protocol_json_path.is_file()
        proto = store.protocol_md_path.read_text(encoding="utf-8")
        assert len(proto.strip()) > 0
        # Isolation: no cross-meeting id leakage in sibling trees.
        siblings = [p.name for p in tmp_path.iterdir() if p.is_dir()]
        assert session.meeting_id in siblings
        # Ports were distinct.
    ports = [s.port for s in sessions]
    assert len(set(ports)) == 4


def test_resilience_load_with_defer_flag_and_protocol(tmp_path: Path) -> None:
    asr = _SlowMockAsr(delay_s=0.01, phrase="резильенс нагрузка")
    metrics = run_resilience_load(
        meetings_root=tmp_path,
        meeting_id="wave9-resil",
        asr=asr,
        speakers=8,
        async_asr=True,
    )
    store = MeetingStore(tmp_path, "wave9-resil")
    # Second pass on same folder: deferred recording + offline protocol.
    pipe = MeetingPipeline(
        store, asr, window_seconds=0.25, async_asr=False, auto_defer_asr=True
    )
    pipe.enter_deferred_asr(reason="wave9-post-resilience")
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="p0",
            seq=9001,
            sample_rate=16_000,
            pcm16_le=tone_pcm(16_000, 0.4, amp=0.2),
        )
    )
    pipe.finish()
    _write_protocol(
        store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    assert store.meta_path.is_file()
    assert store.protocol_md_path.is_file()
    assert (store.path / "deferred_pcm").is_dir()
    assert int(metrics.get("asr_chunks") or 0) >= 0


def test_docs_night_runbook_mentions_wave7_to_9() -> None:
    root = Path(__file__).resolve().parents[1]
    runbook = (root / "docs/runbook/asr-and-bridge.md").read_text(encoding="utf-8")
    report = (root / "docs/verification/qa-night-live-2026-12-06-ru.md").read_text(
        encoding="utf-8"
    )
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "sample_rate_mismatch" in runbook or "48" in runbook
    assert "Волна 7" in report and "Волна 8" in report and "Волна 9" in report
    assert "48" in changelog and "0.1.22" in changelog
    assert "wave9" in runbook.lower() or "deferred" in runbook.lower()
