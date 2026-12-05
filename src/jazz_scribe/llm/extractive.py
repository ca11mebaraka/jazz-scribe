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
    r"(?i)\b("
    r"решили|решение(?:\s+принято)?|договорились|утвердили|принимаем|"
    r"решено"
    r")\b[:\s,—-]*(.+)"
)
# Lever 1: first-person + third-person commitment verbs (RU).
_ACTION_VERB_RE = re.compile(
    r"(?i)\b("
    r"возьму|возьмёт|возьмет|бер[уёе]м?|"
    r"сделаю|сделает|сделаем|"
    r"подготовлю|подготовит|подготовим|подготовь|"
    r"напишу|напишет|проверю|проверит|отправлю|отправит|"
    r"исправлю|заведу|внесу|доделаю|закрываю|"
    r"ответственный|задача"
    r")\b[:\s,—-]*(.+)"
)
# Lever 3: implicit / addressed commitments.
_IMPLICIT_ACTION_RE = re.compile(
    r"(?i)(?:^|\b)(?:"
    r"(?:нужно|надо|нужен|нужна|нужны|требуется|просим)\b[:\s,—-]*(?P<body>.+)"
    r"|пусть\s+(?P<assignee>[А-ЯЁA-Z][\w\-]+)\s+(?P<body2>.+)"
    r")"
)
_ADDRESSED_RE = re.compile(
    r"(?i)^(?P<name>[А-ЯЁA-Z][\w\-]+)\s*[—\-–:]\s*"
    r"(?:пожалуйста[, ]*)?(?P<body>.+)"
)
_QUESTION_RE = re.compile(
    r"(?i)\b(вопрос|открытый вопрос|нужно уточнить|остаётся)\b[:\s,—-]*(.+)"
)
# Lever 2: dates, weekdays, relative deadlines, clock times.
_DEADLINE_RE = re.compile(
    r"(?i)\b("
    r"(?:до|срок|к|на)\s+"
    r"(?:"
    r"\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?"
    r"|\d{1,2}:\d{2}"
    r"|конца\s+недели|конца\s+дня"
    r"|(?:понедельника|вторника|среды|четверга|пятницы|субботы|воскресенья)"
    r"|(?:понедельник|вторник|среду|среде|четверг|пятницу|пятнице|субботу|воскресенье)"
    r"|завтра|послезавтра|утра|вечера"
    r")"
    r"|каждый\s+\w+\s+с\s+\d{1,2}[./]\d{1,2}"
    r")\b"
)
_TOPIC_MARKER_RE = re.compile(
    r"(?i)\b(тема(?:\s+встречи)?|начинаем|открываем|фокус)\b[:\s,—-]*(.+)"
)
_WHO_WILL_RE = re.compile(r"(?i)\bкто\s+возьм")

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
    participant_names = [p.name for p in people]
    texts = [ln.strip() for ln in transcript_lines if ln.strip()]
    bodies = [_strip_speaker(t) for t in texts]

    decisions: list[Decision] = []
    actions: list[ActionItem] = []
    questions: list[str] = []
    discussion_raw: list[str] = []

    for line, body in zip(texts, bodies, strict=True):
        # Interrogative / unresolved "кто возьмёт" is not a commitment.
        if _WHO_WILL_RE.search(body):
            questions.append(body.strip())
            continue

        m = _DECISION_RE.search(body)
        if m:
            decisions.append(
                Decision(text=_clean_tail(m.group(2) or body), decided_by=_speaker_name(line))
            )
            continue

        action = _extract_action(line, body, participant_names)
        if action is not None:
            actions.append(action)
            continue

        m = _QUESTION_RE.search(body)
        if m:
            questions.append(_clean_tail(m.group(2) or body))
            continue
        if body.rstrip().endswith("?"):
            questions.append(body.strip())
            continue
        discussion_raw.append(body)

    # Lever 4: near-duplicate collapse for structured fields.
    decisions = _dedupe_decisions(decisions)
    actions = _dedupe_actions(actions)
    questions = _dedupe_texts(questions)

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


def _extract_action(
    line: str, body: str, participant_names: list[str]
) -> ActionItem | None:
    speaker = _speaker_name(line)

    # Addressed / "пусть X" before generic verbs so owner is not the speaker.
    m = _IMPLICIT_ACTION_RE.search(body)
    if m and not re.search(r"(?i)\b(нужен|нужна|нужно|надо)\s+ли\b", body):
        if body.rstrip().endswith("?"):
            return None
        assignee = m.groupdict().get("assignee")
        what = _clean_tail(m.group("body") or m.group("body2") or body)
        # "Нужен X" without a concrete verb/deadline is often a wish, not a task —
        # keep only when deadline present or body has an action-ish verb.
        soft_need = bool(
            re.search(r"(?i)\b(нужен|нужна|нужны)\b", body) and not assignee
        )
        if soft_need and not _find_deadline(body) and not _ACTION_VERB_RE.search(what):
            pass  # fall through to other extractors
        else:
            owner = None
            if assignee:
                owner = _match_participant(assignee, participant_names) or assignee
            return ActionItem(
                what=what or body, owner=owner, deadline=_find_deadline(body)
            )

    m = _ADDRESSED_RE.match(body)
    if m:
        name = m.group("name")
        owner = _match_participant(name, participant_names) or _match_dative(
            name, participant_names
        )
        what = _clean_tail(m.group("body"))
        if owner and (
            "пожалуйста" in body.lower()
            or re.search(
                r"(?i)\b(пришли|сделай|проверь|подготовь|возьми|обнови|посмотри)\b",
                what,
            )
        ):
            return ActionItem(
                what=what,
                owner=owner,
                deadline=_find_deadline(body),
            )

    m = _ACTION_VERB_RE.search(body)
    if m:
        # Bare acceptance without task substance ("Хорошо, сделаю.") is not an item.
        if re.fullmatch(
            r"(?i)\s*(?:хорошо|ок|окей|принято|ага)[,!]?\s*"
            r"(?:сделаю|возьму|проверю)?[.!]?\s*",
            body,
        ):
            return None
        what = _clean_tail(m.group(2) or body)
        # Bare "задача/ответственный" without substance → skip noise.
        if len(tokens_approx(what)) < 2 and m.group(1).lower() in {
            "задача",
            "ответственный",
        }:
            return None
        # Prefer fuller phrase when capture is only a deadline fragment.
        what_core = re.sub(r"[.!?]+$", "", what or "").strip()
        if (
            _DEADLINE_RE.fullmatch(what_core or "")
            or len(tokens_approx(what_core)) < 2
            or (
                _find_deadline(what_core or "")
                and len(tokens_approx(what_core)) <= 3
                and m.group(1).lower() in {"сделаю", "сделаем", "сделает"}
            )
        ):
            what = _clean_tail(body)
        final_what = what or body
        if len(tokens_approx(final_what)) < 2:
            return None
        return ActionItem(
            what=final_what,
            owner=speaker,
            deadline=_find_deadline(body),
        )
    return None


def _match_dative(name: str, names: list[str]) -> str | None:
    """Map short dative-like forms (Илье→Илья) via stem prefix."""
    stem = (name or "").lower().rstrip("еуам")
    if len(stem) < 3:
        return None
    for full in names:
        if full.lower().startswith(stem[: max(3, len(stem) - 1)]):
            return full
    return None


def _find_deadline(body: str) -> str | None:
    dm = _DEADLINE_RE.search(body)
    return dm.group(0) if dm else None


def _match_participant(name: str, names: list[str]) -> str | None:
    n = (name or "").strip().lower()
    for full in names:
        fl = full.lower()
        if n == fl or n in fl.split() or fl.endswith(n):
            return full
    return None


def tokens_approx(text: str) -> list[str]:
    return re.findall(r"\w+", text or "", flags=re.UNICODE)


def _clean_tail(text: str) -> str:
    text = (text or "").strip(" :,—-")
    # Drop leading fillers from ASR noise.
    text = re.sub(r"(?i)^(да|ну|ээ+|а)\s+", "", text).strip()
    return text


def _dedupe_texts(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if any(_near_dup(item, prev) for prev in out):
            continue
        out.append(item)
    return out


def _dedupe_decisions(items: list[Decision]) -> list[Decision]:
    out: list[Decision] = []
    for item in items:
        if any(_near_dup(item.text, prev.text) for prev in out):
            continue
        out.append(item)
    return out


def _dedupe_actions(items: list[ActionItem]) -> list[ActionItem]:
    out: list[ActionItem] = []
    for item in items:
        dup_i = next((i for i, prev in enumerate(out) if _near_dup(item.what, prev.what)), None)
        if dup_i is None:
            out.append(item)
            continue
        # Prefer richer owner/deadline when merging duplicates.
        prev = out[dup_i]
        out[dup_i] = ActionItem(
            what=prev.what if len(prev.what) >= len(item.what) else item.what,
            owner=prev.owner or item.owner,
            deadline=prev.deadline or item.deadline,
            status=prev.status,
        )
    return out


def _near_dup(a: str, b: str, threshold: float = 0.72) -> bool:
    ta = set(tokens_approx(a.lower()))
    tb = set(tokens_approx(b.lower()))
    if not ta or not tb:
        return normalize_simple(a) == normalize_simple(b)
    inter = len(ta & tb)
    union = len(ta | tb)
    return (inter / union) >= threshold


def normalize_simple(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower().replace("ё", "е"))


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
    # Prefer explicit topic markers near the head of the meeting.
    for ln in lines[:8]:
        body = _strip_speaker(ln)
        m = _TOPIC_MARKER_RE.search(body)
        if m:
            return _clip(_clean_tail(m.group(2) or body))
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
