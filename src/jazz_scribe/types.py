"""Shared DTOs for ingest, roster, and transcripts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class EventType(StrEnum):
    PARTICIPANT_JOINED = "participant_joined"
    PARTICIPANT_LEFT = "participant_left"
    PARTICIPANT_KICKED = "kicked"
    PARTICIPANT_UPDATED = "participant_updated"
    MEETING_STARTED = "meeting_started"
    MEETING_ENDED = "meeting_ended"
    # The room itself ended (host closed it, SDK destroyed it, or the connection
    # dropped for good) - distinct from us choosing to leave.
    ROOM_ENDED = "room_ended"
    AUDIO_SEGMENT = "audio_segment"
    ASR_PROFILE_CHANGED = "asr_profile_changed"
    ASR_MODE_CHANGED = "asr_mode_changed"
    ASR_CHUNK = "asr_chunk"
    ASR_ERROR = "asr_error"
    ASR_QUEUE_OVERFLOW = "asr_queue_overflow"
    ASR_TIMEOUT = "asr_timeout"
    BRIDGE_RECONNECTED = "bridge_reconnected"
    SHUTDOWN = "shutdown"
    # Chat / scribe (IPC v1.1)
    CHAT_MESSAGE = "chat_message"
    CHAT_MESSAGE_EDITED = "chat_message_edited"
    CHAT_MESSAGE_DELETED = "chat_message_deleted"
    SCRIBE_COMMAND = "scribe_command"
    SCRIBE_NOTE = "scribe_note"
    SCRIBE_STATE = "scribe_state"
    SCRIBE_REPLY = "scribe_reply"
    CHAT_GAP = "chat_gap"


@dataclass(slots=True)
class ParticipantRecord:
    id: str
    name: str
    joined_at: str
    left_at: str | None = None
    rejoin_count: int = 0
    # Durable SDK identity (userId / identity / sub) when the bridge provides it.
    identity: str | None = None
    # Other session participant_ids merged into this canonical row.
    aliases: list[str] = field(default_factory=list)


@dataclass(slots=True)
class MeetingEvent:
    ts: str
    type: str
    participant_id: str | None = None
    participant_name: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass(slots=True)
class PcmFrame:
    participant_id: str
    seq: int
    sample_rate: int
    pcm16_le: bytes


@dataclass(slots=True)
class TranscriptSegment:
    ts_start: str
    ts_end: str
    participant_id: str
    participant_name: str
    text: str
    engine: str
    model: str
    is_partial: bool = False
    # Pre-polish ASR string; None means identical to ``text`` (legacy rows).
    raw_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Omit raw_text when equal / unset to keep older consumers compact.
        if data.get("raw_text") is None or data.get("raw_text") == data.get("text"):
            data.pop("raw_text", None)
        return data

    def markdown_line(self) -> str:
        return f"[{self.ts_start}] {self.participant_name}: {self.text}"
