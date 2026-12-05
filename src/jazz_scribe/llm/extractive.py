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

# Soft caps: sample evenly across the whole meeting (do not truncate the tail).
_MAX_SUMMARY_SNIPPETS = 6
_MAX_DISCUSSION_POINTS = 24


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
    bodies = [_strip_speaker(t) for t in texts]

    decisions: list[Decision] = []
    actions: list[ActionItem] = []
    questions: list[str] = []
    discussion_raw: list[str] = []

    for line, body in zip(texts, bodies, strict=True):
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
        discussion_raw.append(body)

    # Cover the whole meeting: even sample instead of keeping only the first N.
    discussion_points = _even_sample(discussion_raw, _MAX_DISCUSSION_POINTS)
    summary_parts = _even_sample(bodies, _MAX_SUMMARY_SNIPPETS)
    summary = " ".join(summary_parts) if summary_parts else "Транскрипт пуст."

    discussions: list[Discussion] = []
    if discussion_points:
        mid = max(1, (len(discussion_points) + 1) // 2)
        discussions.append(
            Discussion(title="Основное обсуждение", points=discussion_points[:mid])
        )
        if discussion_points[mid:]:
            discussions.append(
                Discussion(title="Дополнительно", points=discussion_points[mid:])
            )

    topic = _guess_topic(texts, decisions=decisions, actions=actions, questions=questions)
    return MeetingProtocol(
        topic=topic,
        participants=people,
        summary=summary,
        key_discussions=discussions,
        decisions=decisions,
        action_items=actions,
        open_questions=questions,
        meta={
            "mode": "extractive",
            "warnings": warnings or [],
            "transcript_lines": len(texts),
            "discussion_points_kept": len(discussion_points),
        },
    )


def _even_sample(items: list[str], k: int) -> list[str]:
    """Pick up to k items evenly spaced across the list (preserves order)."""
    if k <= 0 or not items:
        return []
    if len(items) <= k:
        return list(items)
    if k == 1:
        return [items[len(items) // 2]]
    idxs = [round(i * (len(items) - 1) / (k - 1)) for i in range(k)]
    # Deduplicate while preserving order (rounding can collide on small lists).
    out: list[str] = []
    seen: set[int] = set()
    for i in idxs:
        if i in seen:
            continue
        seen.add(i)
        out.append(items[i])
    return out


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


def _guess_topic(
    lines: list[str],
    *,
    decisions: list[Decision],
    actions: list[ActionItem],
    questions: list[str],
) -> str:
    if decisions:
        return _clip(decisions[0].text)
    if actions:
        return _clip(actions[0].what)
    if questions:
        return _clip(questions[0])
    if not lines:
        return "Встреча без транскрипта"
    # Prefer a mid-meeting line over the very first greeting/backchannel.
    bodies = [_strip_speaker(ln) for ln in lines]
    substantive = [b for b in bodies if len(b.split()) >= 4]
    pool = substantive or bodies
    pick = pool[len(pool) // 2]
    return _clip(pick)


def _clip(text: str, limit: int = 80) -> str:
    text = (text or "").strip()
    return (text[:limit] + "...") if len(text) > limit else text
