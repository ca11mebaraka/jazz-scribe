"""Synthetic regressions for #254 P0: cross-speaker echo + capture timestamps."""

from __future__ import annotations

import json
import time
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, _iso_add_seconds
from jazz_scribe.segmenter import AudioSegment


class _FixedPhraseAsr:
    """Return a canned phrase regardless of PCM (echo / catch-up tests)."""

    name = "mock"
    model = "fixed"
    cpu_threads = 1

    def __init__(self, phrase: str) -> None:
        self.phrase = phrase
        self.calls = 0

    def transcribe(self, segment: AudioSegment) -> str:
        self.calls += 1
        return self.phrase


def _pcm(seconds: float = 0.5, *, amplitude: int = 4000) -> bytes:
    # 16 kHz mono PCM16: non-zero so pcm_rms > 0.
    n = int(16_000 * seconds)
    sample = amplitude.to_bytes(2, "little", signed=True)
    return sample * n


def test_cross_speaker_echo_keeps_one_transcript_line(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "echo-cross")
    phrase = "это достаточно длинная фраза для эхо-фильтра"
    asr = _FixedPhraseAsr(phrase)
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"p1": "P1 Synthetic", "p2": "P2 Synthetic", "p3": "P3 Synthetic"},
        polish=None,
    )
    # Disable polish via empty options already — Mock polish may alter text.
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)

    loud = _pcm(0.4, amplitude=8000)
    quiet = _pcm(0.4, amplitude=500)
    t0 = "2026-12-17T12:00:00Z"
    pipe._transcribe_and_flush(
        AudioSegment("p1", 0, 0, 16_000, loud, captured_at=t0),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment("p2", 1, 1, 16_000, quiet, captured_at=t0),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment("p3", 2, 2, 16_000, quiet, captured_at=t0),
        enqueued_at=None,
    )
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "p1"
    assert phrase in rows[0]["text"]
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 2


def test_cross_speaker_echo_quiet_then_loud_keeps_first_only(tmp_path: Path) -> None:
    """Quiet-first then louder copy must not dual-attribute (Dot #255 blocker)."""
    store = MeetingStore(tmp_path, "echo-quiet-loud")
    phrase = "это достаточно длинная фраза для эхо-фильтра"
    asr = _FixedPhraseAsr(phrase)
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"p1": "P1 Synthetic", "p2": "P2 Synthetic"},
        polish=None,
    )
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)

    quiet = _pcm(0.4, amplitude=500)
    loud = _pcm(0.4, amplitude=8000)
    t0 = "2026-12-17T12:00:00Z"
    pipe._transcribe_and_flush(
        AudioSegment("p1", 0, 0, 16_000, quiet, captured_at=t0),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment("p2", 1, 1, 16_000, loud, captured_at=t0),
        enqueued_at=None,
    )
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "p1"
    assert phrase in rows[0]["text"]
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_cross_speaker_different_text_both_kept(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "echo-neg")
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"a": "A Synthetic", "b": "B Synthetic"},
    )
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)

    class _AltAsr(_FixedPhraseAsr):
        def transcribe(self, segment: AudioSegment) -> str:
            return (
                "первая длинная реплика спикера альфа"
                if segment.participant_id == "a"
                else "вторая длинная реплика спикера бета"
            )

    pipe.asr = _AltAsr("unused")
    t0 = "2026-12-17T12:00:10Z"
    pipe._transcribe_and_flush(
        AudioSegment("a", 0, 0, 16_000, _pcm(), captured_at=t0),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment("b", 1, 1, 16_000, _pcm(), captured_at=t0),
        enqueued_at=None,
    )
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 2
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_deferred_identical_phrase_hours_apart_not_echo(tmp_path: Path) -> None:
    """Deferred catch-up: same text, Δcaptured_at in hours, burst flush — keep both.

    Regression for post-merge Dot B1 (#254 / PR #255): echo window must use
    captured_at, not monotonic ASR flush time.
    """
    store = MeetingStore(tmp_path, "echo-deferred-hours")
    phrase = "это достаточно длинная фраза для эхо-фильтра"
    asr = _FixedPhraseAsr(phrase)
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"a": "A Synthetic", "b": "B Synthetic"},
        polish=None,
    )
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)

    pcm = _pcm(0.4, amplitude=4000)
    # Hours apart in wall-clock capture; flushed back-to-back (deferred burst).
    pipe._transcribe_and_flush(
        AudioSegment("a", 0, 0, 16_000, pcm, captured_at="2026-12-17T10:00:00Z"),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment("b", 1, 1, 16_000, pcm, captured_at="2026-12-17T12:30:00Z"),
        enqueued_at=None,
    )
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 2
    assert {r["participant_id"] for r in rows} == {"a", "b"}
    assert rows[0]["ts_start"] == "2026-12-17T10:00:00Z"
    assert rows[1]["ts_start"] == "2026-12-17T12:30:00Z"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_cross_speaker_echo_within_two_seconds_captured_at_suppressed(
    tmp_path: Path,
) -> None:
    """Real acoustic echo: identical phrase with Δcaptured_at < 2s is suppressed."""
    store = MeetingStore(tmp_path, "echo-captured-close")
    phrase = "это достаточно длинная фраза для эхо-фильтра"
    asr = _FixedPhraseAsr(phrase)
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"a": "A Synthetic", "b": "B Synthetic"},
        polish=None,
    )
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)

    pcm = _pcm(0.4, amplitude=4000)
    pipe._transcribe_and_flush(
        AudioSegment("a", 0, 0, 16_000, pcm, captured_at="2026-12-17T10:00:00Z"),
        enqueued_at=None,
    )
    pipe._transcribe_and_flush(
        AudioSegment(
            "b",
            1,
            1,
            16_000,
            pcm,
            captured_at="2026-12-17T10:00:01Z",
        ),
        enqueued_at=None,
    )
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "a"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_deferred_catchup_uses_capture_timestamps(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "defer-ts")

    class _SeqAsr(_FixedPhraseAsr):
        def __init__(self) -> None:
            super().__init__("unused")
            self._n = 0

        def transcribe(self, segment: AudioSegment) -> str:
            self._n += 1
            # Unique bodies so same-speaker consecutive dedupe does not collapse.
            return f"догон длинной реплики номер {self._n} после отложенного режима"

    asr = _SeqAsr()
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"alice": "Алиса Synthetic"},
    )
    from jazz_scribe.asr.polish import PolishOptions

    pipe.polish = PolishOptions(enabled=False)
    pipe.enter_deferred_asr(reason="test")
    assert pipe.asr_mode == "deferred"

    t_cap = "2026-12-17T13:00:00Z"
    for i in range(3):
        seg = AudioSegment(
            "alice",
            i,
            i,
            16_000,
            _pcm(0.3),
            captured_at=_iso_add_seconds(t_cap, i * 5),
        )
        pipe._enqueue_segment(seg)

    assert len(pipe._deferred_segments) == 3
    meta_files = list((store.path / "deferred_pcm").glob("*.json"))
    assert len(meta_files) == 3

    pipe.finish()
    # Catch-up must not stamp everything at finish wall-clock.
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 3
    starts = [r["ts_start"] for r in rows]
    assert starts[0] == "2026-12-17T13:00:00Z"
    assert starts[1] == "2026-12-17T13:00:05Z"
    assert starts[2] == "2026-12-17T13:00:10Z"
    # Ends are capture + audio duration (not a single finish cluster).
    assert rows[0]["ts_end"] != rows[2]["ts_end"]


def test_pcm_silence_watchdog_emits_and_sends_resume(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "pcm-silence")
    controls: list[bytes] = []
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        control_sender=lambda b: controls.append(b) or len(b),
        names={"remote": "Remote Synthetic"},
    )
    # Throttle window == silence threshold. Keep it well above CI/coverage
    # scheduling jitter (0.05s flaked on Windows py3.12: second call escaped).
    pipe._pcm_silence_seconds = 5.0
    pipe.handle_event_payload(
        {
            "ts": "2026-12-17T14:00:00Z",
            "type": "participant_joined",
            "participant_id": "remote",
            "participant_name": "Remote Synthetic",
        }
    )
    pipe._note_pcm_activity(source="test")
    # Pretend last activity was long ago (past threshold).
    pipe._last_pcm_activity_mono = time.monotonic() - 10.0
    pipe._maybe_pcm_silence_watchdog()

    events = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    silence = [
        e
        for e in events
        if e.get("type") == "bridge_status"
        and (e.get("detail") or {}).get("phase") == "pcm_silence"
    ]
    assert len(silence) == 1
    assert pipe.metrics_snapshot()["pcm_silence_recoveries"] == 1
    assert any(b"set_pcm_capture" in c for c in controls)

    # Throttled: immediate second call must not spam (window = 5s).
    n_controls = len(controls)
    pipe._maybe_pcm_silence_watchdog()
    assert len(controls) == n_controls
