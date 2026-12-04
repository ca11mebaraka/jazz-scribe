"""Extractive protocol builder (provider=none / fallback)."""

from __future__ import annotations

import re
from typing import Any

from jazz_scribe.llm.types import (
    ActionItem,
    Decision,
    Discussion,
    MeetingProtocol,
    ProtocolParticipant,
)

_DECISION_RE = re.compile(
    r"(?i)\b(решили|решение|договорились|утвердили|принимаем)\b[:\s]*(.+)"
)
_ACTION_RE = re.compile(
    r"(?i)\b(возьму|возьмёт|возьмет|сделает|подготовит|ответственный|задача)\b[:\s]*(.+)"
)
_QUESTION_RE = re.compile(r"(?i)\b(вопрос|открытый вопрос|нужно уточнить)\b[:\s]*(.+)")
_DEADLINE_RE = re.compile(r"(?i)\b(до|срок|к)\s+(\d{1,2}[./]\d{1,2}|\w+дня|\w+ недели)\b")


def build_extractive_protocol(
    *,
    transcript_lines: list[str],
    participants: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
) -> MeetingProtocol:
    people = [
        ProtocolParticipant(
            name=str(p.get("name") or p.get("id") or "Участник"),
            joined_at=p.get("joined_at"),
            left_at=p.get("left_at"),
        )
        for p in (participants or [])
    ]
    texts = [ln.strip() for ln in transcript_lines if ln.strip()]
    summary_parts = texts[:5]
    summary = (
        " ".join(_strip_speaker(t) for t in summary_parts) if summary_parts else "Транскрипт пуст."
    )

    decisions: list[Decision] = []
    actions: list[ActionItem] = []
    questions: list[str] = []
    discussion_points: list[str] = []

    for line in texts:
        body = _strip_speaker(line)
        m = _DECISION_RE.search(body)
        if m:
            decisions.append(Decision(text=m.group(2).strip() or body))
            continue
        m = _ACTION_RE.search(body)
        if m:
            owner = _speaker_name(line)
            deadline = None
            dm = _DEADLINE_RE.search(body)
            if dm:
                deadline = dm.group(0)
            actions.append(
                ActionItem(what=m.group(2).strip() or body, owner=owner, deadline=deadline)
            )
            continue
        m = _QUESTION_RE.search(body)
        if m:
            questions.append(m.group(2).strip() or body)
            continue
        if len(discussion_points) < 8:
            discussion_points.append(body)

    discussions: list[Discussion] = []
    if discussion_points:
        mid = max(1, len(discussion_points) // 2)
        discussions.append(Discussion(title="Основное обсуждение", points=discussion_points[:mid]))
        if discussion_points[mid:]:
            discussions.append(
                Discussion(title="Дополнительно", points=discussion_points[mid:])
            )

    topic = _guess_topic(texts)
    return MeetingProtocol(
        topic=topic,
        participants=people,
        summary=summary,
        key_discussions=discussions,
        decisions=decisions,
        action_items=actions,
        open_questions=questions,
        meta={"mode": "extractive", "warnings": warnings or []},
    )


def _strip_speaker(line: str) -> str:
    if "] " in line and line.startswith("["):
        rest = line.split("] ", 1)[-1]
        if ": " in rest:
            return rest.split(": ", 1)[-1]
        return rest
    if ": " in line:
        return line.split(": ", 1)[-1]
    return line


def _speaker_name(line: str) -> str | None:
    if "] " in line and line.startswith("["):
        rest = line.split("] ", 1)[-1]
        if ": " in rest:
            return rest.split(": ", 1)[0].strip()
    return None


def _guess_topic(lines: list[str]) -> str:
    if not lines:
        return "Встреча без транскрипта"
    first = _strip_speaker(lines[0])
    return (first[:80] + "…") if len(first) > 80 else first
