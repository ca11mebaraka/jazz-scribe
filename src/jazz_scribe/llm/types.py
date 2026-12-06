"""LLM DTOs and MeetingProtocol structure."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class ChatMessage:
    role: str
    content: str


@dataclass(slots=True)
class CompletionRequest:
    messages: list[ChatMessage]
    temperature: float = 0.2
    max_tokens: int = 2048
    response_json: bool = True


@dataclass(slots=True)
class CompletionResult:
    content: str
    model: str
    provider: str


@dataclass(slots=True)
class ActionItem:
    what: str
    owner: str | None = None
    deadline: str | None = None
    status: str = "open"
    source_ts: str | None = None
    confidence: float | None = None


@dataclass(slots=True)
class Discussion:
    title: str
    points: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Decision:
    text: str
    decided_by: str | None = None
    rationale: str | None = None
    source_ts: str | None = None


@dataclass(slots=True)
class ProtocolParticipant:
    name: str
    role: str | None = None
    joined_at: str | None = None
    left_at: str | None = None


@dataclass(slots=True)
class MeetingProtocol:
    topic: str
    participants: list[ProtocolParticipant]
    summary: str
    key_discussions: list[Discussion]
    decisions: list[Decision]
    action_items: list[ActionItem]
    open_questions: list[str]
    schema_version: str = "1.0"
    language: str = "ru"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def empty_protocol(*, mode: str, warnings: list[str] | None = None) -> MeetingProtocol:
    """Placeholder protocol that round-trips through ``parse_protocol``."""
    return MeetingProtocol(
        topic="Без темы",
        participants=[],
        summary="Нет резюме",
        key_discussions=[],
        decisions=[],
        action_items=[],
        open_questions=[],
        meta={"mode": mode, "warnings": warnings or []},
    )
