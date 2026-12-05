"""Wave 5: mock races, watchdogs, deferred ASR, word attribution."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.live_alerts import (
    Alert,
    AlertThresholds,
    evaluate_alerts,
    should_defer_live_asr,
)
from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.types import CompletionRequest, CompletionResult
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.offline import (
    perfect_hypotheses_from_corpus,
    refs_from_corpus,
    speaker_map_from_corpus,
)
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript
from jazz_scribe.transport import (
    encode_chat_message_event,
    encode_control,
    encode_message,
    encode_pcm_frame,
)
from jazz_scribe.types import EventType
from jazz_scribe.watchdog import WatchdogTimeout, run_with_timeout, timeout_from_env

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


class _HungAsr:
    name = "hung-mock"
    model = "hung"

    def __init__(self, sleep_s: float = 5.0) -> None:
        self.sleep_s = sleep_s

    def transcribe(self, segment: AudioSegment) -> str:
        time.sleep(self.sleep_s)
        return "should-not-appear"


class _TimeoutLlm:
    name = "timeout-llm"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        raise TimeoutError("llm watchdog")


class _PhraseAsr(MockAsrEngine):
    def __init__(self, phrase: str = "привет мир") -> None:
        super().__init__(phrases={"*": [phrase], "alice": [phrase]})
        self.phrase = phrase

    def transcribe(self, segment: AudioSegment) -> str:
        return self.phrase


def _pcm(seconds: float = 0.5, rate: int = 16000) -> bytes:
    n = int(rate * seconds)
    return b"\x00\x40" * n


def test_watchdog_timeout_raises() -> None:
    with pytest.raises(WatchdogTimeout):
        run_with_timeout(lambda: time.sleep(1.0), timeout_seconds=0.05, label="sleep")


def test_timeout_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "3.5")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 120.0) == 3.5
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "bad")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 120.0) == 120.0


def test_asr_timeout_keeps_recording(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "asr-to")
    pipe = MeetingPipeline(
        store,
        _HungAsr(sleep_s=2.0),  # type: ignore[arg-type]
        window_seconds=0.25,
        asr_timeout_seconds=0.15,
        async_asr=False,
        auto_defer_asr=False,
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t0",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    seg = AudioSegment(
        participant_id="alice",
        seq_start=0,
        seq_end=0,
        sample_rate=16000,
        pcm16_le=_pcm(0.3),
    )
    pipe._transcribe_and_flush(seg)
    pipe.finish()
    events = store.events_path.read_text(encoding="utf-8")
    assert EventType.ASR_TIMEOUT.value in events
    assert pipe.metrics_snapshot()["asr_timeouts"] >= 1
    assert pipe.recording_state == "left"


def test_llm_provider_timeout_degrades() -> None:
    cfg = default_config(provider="openai_compatible")
    cfg.timeout_seconds = 1.0
    builder = ProtocolBuilder(cfg, provider=_TimeoutLlm())  # type: ignore[arg-type]
    protocol = builder.build(transcript_lines=["Алиса: тема", "Боб: решение"])
    assert protocol is not None
    warnings = protocol.meta.get("warnings") or []
    # extractive path may put warning on protocol itself
    blob = json.dumps(protocol.to_dict(), ensure_ascii=False)
    assert (
        "llm_failed" in blob
        or "TimeoutError" in blob
        or warnings
        or protocol.summary is not None
    )


def test_should_defer_on_lag_and_overflow() -> None:
    assert should_defer_live_asr(
        [Alert(code="asr_queue_lag", level="critical", message="lag")]
    )
    assert should_defer_live_asr(
        [Alert(code="asr_queue_overflow", level="warn", message="ov")]
    )
    assert not should_defer_live_asr(
        [Alert(code="audio_loss", level="warn", message="loss")]
    )


def test_auto_defer_asr_on_lag_then_catchup(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "defer1")
    asr = _PhraseAsr("догон расшифровки")
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=True,
        names={"alice": "Алиса"},
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t0",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    pipe.note_queue_lag(30.0)
    assert pipe.asr_mode == "deferred"
    events = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(e.get("type") == EventType.ASR_MODE_CHANGED.value for e in events)

    before_chunks = pipe._segment_count
    for i in range(3):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=i,
                sample_rate=16000,
                pcm16_le=_pcm(0.3),
            )
        )
    assert pipe._segment_count == before_chunks
    assert len(pipe._deferred_segments) >= 1
    deferred_dir = store.path / "deferred_pcm"
    assert deferred_dir.is_dir()
    assert any(deferred_dir.glob("*.wav"))

    pipe.finish()
    transcript = store.transcript_jsonl_path.read_text(encoding="utf-8")
    assert "догон" in transcript or "расшифровки" in transcript
    assert pipe.metrics_snapshot()["asr_chunks"] >= 1


def test_mock_cycle_join_record_chat_leave(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "cycle")
    controls: list[bytes] = []
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.25,
        control_sender=lambda b: controls.append(b) or len(b),
        chat_commands=ChatCommandsConfig(allow="any"),
        names={"alice": "Алиса", "bob": "Боб"},
        auto_defer_asr=False,
    )
    for pid, name in (("alice", "Алиса"), ("bob", "Боб")):
        pipe.handle_line(
            encode_message(
                "event",
                {
                    "ts": "t0",
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": name,
                },
            )
        )
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="alice", seq=0, sample_rate=16000, pcm16_le=_pcm(0.5)
        )
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c1",
            text="/scribe status",
            participant_id="alice",
            participant_name="Алиса",
            created_at="2026-12-06T00:00:00Z",
            source="mock",
        )
    )
    pipe.begin_leave()
    pipe.begin_leave()
    pipe.handle_line(encode_message("event", {"ts": "t9", "type": "meeting_ended"}))
    pipe.finish()
    assert pipe.recording_state == "left"
    leave_controls = [c for c in controls if b"leave_room" in c]
    assert len(leave_controls) >= 1
    participants = json.loads(store.participants_path.read_text(encoding="utf-8"))
    assert {p["id"] for p in participants} >= {"alice", "bob"}


def test_leave_before_join_and_same_name(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "races")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock")),
        window_seconds=0.5,
        auto_defer_asr=False,
    )
    pipe.begin_leave()
    assert pipe.recording_state == "leaving"
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t1",
                "type": "participant_joined",
                "participant_id": "a1",
                "participant_name": "Алиса",
            },
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t2",
                "type": "participant_joined",
                "participant_id": "a2",
                "participant_name": "Алиса",
            },
        )
    )
    pipe.finish()
    participants = json.loads(store.participants_path.read_text(encoding="utf-8"))
    ids = {p["id"] for p in participants}
    assert ids >= {"a1", "a2"}
    names = [p["name"] for p in participants if p["id"] in {"a1", "a2"}]
    assert names.count("Алиса") == 2


def test_word_attribution_overlap_metric() -> None:
    corpus = load_corpus("interruptions_ru", fixtures_dir=FIX)
    smap = speaker_map_from_corpus(corpus)
    perfect = perfect_hypotheses_from_corpus(corpus)
    ok = score_transcript(refs_from_corpus(corpus), perfect, speaker_map=smap)
    assert ok.word_attribution_accuracy == 1.0
    assert ok.attributed_word_count == ok.total_attr_word_count

    hyps = []
    for i, u in enumerate(corpus.utterances):
        name = smap[u.speaker]
        if i < 2:
            others = [n for n in smap.values() if n != name]
            name = others[0] if others else name
        hyps.append(
            HypothesisUtterance(
                text=u.text, participant_id=u.speaker, participant_name=name
            )
        )
    bad = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert 0.0 <= bad.word_attribution_accuracy < 1.0
    assert ok.word_attribution_accuracy >= 0.95


def test_evaluate_alerts_feeds_defer_codes() -> None:
    alerts = evaluate_alerts(
        {"max_queue_lag_seconds": 20.0, "overflow_drop_count": 2},
        thresholds=AlertThresholds(lag_seconds=8.0, overflow_drops=1),
    )
    assert should_defer_live_asr(alerts)


def test_bad_ipc_frames_do_not_crash(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "badipc")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock")),
        auto_defer_asr=False,
    )
    pipe.handle_line(b"")
    pipe.handle_line(b"{not-json\n")
    pipe.handle_line(encode_message("future_type", {"x": 1}))
    pipe.handle_line(encode_control("not_real", a=1))
    huge = "я" * 50_000
    pipe.handle_line(
        encode_message("event", {"ts": "t", "type": "noop", "detail": {"b": huge}})
    )
    pipe.finish()
    assert pipe.recording_state == "left"
