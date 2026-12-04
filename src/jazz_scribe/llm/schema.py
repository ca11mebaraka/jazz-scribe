"""Lightweight validation for MeetingProtocol dicts."""

from __future__ import annotations

from typing import Any

from jazz_scribe.llm.types import (
    ActionItem,
    Decision,
    Discussion,
    MeetingProtocol,
    ProtocolParticipant,
)


class ProtocolValidationError(ValueError):
    """Protocol JSON failed validation."""


def parse_protocol(data: dict[str, Any]) -> MeetingProtocol:
    if not isinstance(data, dict):
        raise ProtocolValidationError("protocol must be object")
    required = [
        "topic",
        "participants",
        "summary",
        "key_discussions",
        "decisions",
        "action_items",
        "open_questions",
    ]
    for key in required:
        if key not in data:
            raise ProtocolValidationError(f"missing field: {key}")

    participants = [
        ProtocolParticipant(
            name=str(p.get("name") or ""),
            role=p.get("role"),
            joined_at=p.get("joined_at"),
            left_at=p.get("left_at"),
        )
        for p in (data.get("participants") or [])
        if isinstance(p, dict) and p.get("name")
    ]
    discussions = []
    for d in data.get("key_discussions") or []:
        if not isinstance(d, dict):
            continue
        points = [str(x) for x in (d.get("points") or []) if str(x).strip()]
        title = str(d.get("title") or "").strip()
        if title and points:
            discussions.append(Discussion(title=title, points=points))
    decisions = []
    for d in data.get("decisions") or []:
        if isinstance(d, dict) and d.get("text"):
            decisions.append(
                Decision(
                    text=str(d["text"]),
                    decided_by=d.get("decided_by"),
                    rationale=d.get("rationale"),
                )
            )
        elif isinstance(d, str) and d.strip():
            decisions.append(Decision(text=d.strip()))
    actions = []
    for a in data.get("action_items") or []:
        if not isinstance(a, dict):
            continue
        what = str(a.get("what") or a.get("text") or "").strip()
        if not what:
            continue
        actions.append(
            ActionItem(
                what=what,
                owner=a.get("owner") or a.get("assignee"),
                deadline=a.get("deadline") or a.get("due"),
                status=str(a.get("status") or "open"),
            )
        )
    questions = [str(q).strip() for q in (data.get("open_questions") or []) if str(q).strip()]
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    return MeetingProtocol(
        schema_version=str(data.get("schema_version") or "1.0"),
        language=str(data.get("language") or "ru"),
        topic=str(data["topic"]).strip() or "Без темы",
        participants=participants,
        summary=str(data["summary"] or "").strip(),
        key_discussions=discussions,
        decisions=decisions,
        action_items=actions,
        open_questions=questions,
        meta=meta,
    )
