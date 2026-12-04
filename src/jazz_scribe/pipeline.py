"""Meeting pipeline skeleton: events + PCM → roster + incremental transcript."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import Roster
from jazz_scribe.segmenter import FixedWindowSegmenter
from jazz_scribe.transport import decode_message, decode_pcm_payload
from jazz_scribe.types import EventType, MeetingEvent, TranscriptSegment


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class MeetingPipeline:
    def __init__(
        self,
        store: MeetingStore,
        asr: AsrEngine,
        *,
        window_seconds: float = 1.0,
        names: dict[str, str] | None = None,
        asr_profile: str = "balanced",
        lag_downgrade_seconds: float = 8.0,
    ) -> None:
        self.store = store
        self.asr = asr
        self.roster = Roster(store)
        self.segmenter = FixedWindowSegmenter(window_seconds=window_seconds)
        self._names = names or {}
        self._ended = False
        self.asr_profile = asr_profile
        self.lag_downgrade_seconds = lag_downgrade_seconds
        self._segment_count = 0
        self._last_flush_mono: float | None = None

    def handle_line(self, line: bytes | str) -> None:
        msg_type, payload = decode_message(line)
        if msg_type == "event":
            self.handle_event_payload(payload)
        elif msg_type == "pcm_frame":
            self.handle_pcm_payload(payload)
        elif msg_type == "shutdown":
            self.finish()
        else:
            raise ValueError(f"unknown message type: {msg_type}")

    def handle_event_payload(self, payload: dict[str, Any]) -> None:
        event = MeetingEvent(
            ts=str(payload.get("ts") or _utc_now()),
            type=str(payload["type"]),
            participant_id=payload.get("participant_id"),
            participant_name=payload.get("participant_name"),
            detail=dict(payload.get("detail") or {}),
        )
        if event.participant_id and event.participant_name:
            self._names[event.participant_id] = event.participant_name
        if event.type in {
            EventType.PARTICIPANT_JOINED.value,
            EventType.PARTICIPANT_LEFT.value,
            EventType.PARTICIPANT_UPDATED.value,
        }:
            self.roster.handle_event(event)
        else:
            # meeting_started/ended, bridge_reconnected, asr_profile_changed, …
            self.store.append_event(event)
        if event.type == EventType.MEETING_ENDED.value:
            self.finish()

    def handle_pcm_payload(self, payload: dict[str, Any]) -> None:
        participant_id, seq, sample_rate, pcm = decode_pcm_payload(payload)
        for segment in self.segmenter.push(participant_id, seq, sample_rate, pcm):
            self._transcribe_and_flush(segment)

    def finish(self) -> None:
        if self._ended:
            return
        for segment in self.segmenter.flush():
            self._transcribe_and_flush(segment)
        self._ended = True

    def note_queue_lag(self, lag_seconds: float) -> None:
        """Apply ASR speed-profile downgrade when segment queue lag is high (M5)."""
        from jazz_scribe.asr.profiles import suggest_profile_downgrade

        if lag_seconds < self.lag_downgrade_seconds:
            return
        suggested = suggest_profile_downgrade(self.asr_profile, queue_lag_seconds=lag_seconds)
        if suggested == self.asr_profile:
            return
        previous = self.asr_profile
        self.asr_profile = suggested
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_PROFILE_CHANGED.value,
                detail={
                    "from": previous,
                    "to": suggested,
                    "queue_lag_seconds": lag_seconds,
                },
            )
        )

    def _transcribe_and_flush(self, segment: Any) -> None:
        import time

        started = time.monotonic()
        cpu0 = time.process_time()
        if self._last_flush_mono is not None:
            self.note_queue_lag(started - self._last_flush_mono)
        text = self.asr.transcribe(segment).strip()
        ended = time.monotonic()
        cpu1 = time.process_time()
        self._last_flush_mono = ended
        self._segment_count += 1
        audio_seconds = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
        latency_ms = (ended - started) * 1000.0
        rtf = (ended - started) / audio_seconds if audio_seconds > 0 else 0.0
        cpu_seconds = max(0.0, cpu1 - cpu0)
        name = self._names.get(segment.participant_id, segment.participant_id)
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_CHUNK.value,
                participant_id=segment.participant_id,
                participant_name=name,
                detail={
                    "engine": self.asr.name,
                    "model": getattr(self.asr, "model", None),
                    "profile": self.asr_profile,
                    "audio_seconds": round(audio_seconds, 3),
                    "latency_ms": round(latency_ms, 1),
                    "rtf": round(rtf, 3),
                    "cpu_seconds": round(cpu_seconds, 3),
                    "text_chars": len(text),
                    "empty": not bool(text),
                },
            )
        )
        if not text:
            return
        now = _utc_now()
        self.store.append_transcript_segment(
            TranscriptSegment(
                ts_start=now,
                ts_end=now,
                participant_id=segment.participant_id,
                participant_name=name,
                text=text,
                engine=self.asr.name,
                model=self.asr.model,
            )
        )


def run_fixture_lines(
    lines: list[str | bytes],
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    window_seconds: float = 1.0,
    meta: dict[str, Any] | None = None,
) -> MeetingStore:
    store = MeetingStore(meetings_root, meeting_id)
    store.write_meta(meta or {"source": "fixture", "app_version": "0.0.0"})
    pipeline = MeetingPipeline(store, asr, window_seconds=window_seconds)
    for line in lines:
        pipeline.handle_line(line)
    pipeline.finish()
    return store
