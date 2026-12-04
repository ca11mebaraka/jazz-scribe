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
    ) -> None:
        self.store = store
        self.asr = asr
        self.roster = Roster(store)
        self.segmenter = FixedWindowSegmenter(window_seconds=window_seconds)
        self._names = names or {}
        self._ended = False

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
            EventType.MEETING_STARTED.value,
            EventType.MEETING_ENDED.value,
        }:
            if event.type in {
                EventType.PARTICIPANT_JOINED.value,
                EventType.PARTICIPANT_LEFT.value,
                EventType.PARTICIPANT_UPDATED.value,
            }:
                self.roster.handle_event(event)
            else:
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

    def _transcribe_and_flush(self, segment: Any) -> None:
        text = self.asr.transcribe(segment).strip()
        if not text:
            return
        name = self._names.get(segment.participant_id, segment.participant_id)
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
