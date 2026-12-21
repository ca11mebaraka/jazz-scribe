"""Extractive protocol builder (provider=none / fallback)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from jazz_scribe.chat_sanitize import sanitize_display_name
from jazz_scribe.llm.confidence import (
    DEFAULT_ACTION_THRESHOLD,
    filter_actions_by_confidence,
    score_action,
)
from jazz_scribe.llm.deadlines import (
    enrich_deadline_label,
    find_deadline_span,
    parse_meeting_anchor,
)
from jazz_scribe.llm.oral_normalize import normalize_oral
from jazz_scribe.llm.types import (
    ActionItem,
    Decision,
    Discussion,
    MeetingProtocol,
    ProtocolParticipant,
)

_DECISION_RE = re.compile(
    r"(?i)(?:\b|^)("
    r"решили|решение(?:\s+принято)?|договорились|утвердили|принимаем|"
    r"решено|"
    r"we\s+decided|decided"
    r")(?:\b|[:\s,—-]+)[:\s,—-]*(.+)"
)
# Commitment verbs (avoid bare «берём» proposals that are not commitments).
_ACTION_VERB_RE = re.compile(
    r"(?i)\b("
    r"возьму|возьмёт|возьмет|возьмём|возьмем|беру|"
    r"сделаю|сделает|сделаем|"
    r"подготовлю|подготовит|подготовим|подготовь|"
    r"напишу|напишет|проверю|проверит|посмотрит|посмотрим|отправлю|отправит|"
    r"пришлю|пришлёт|пришлет|соберу|соберёт|соберет|"
    r"подхватит|подхвачу|поручаем|поручим|делегируем|"
    r"исправлю|заведу|внесу|доделаю|закрываю|закрой|закрою|закроет|закроем|"
    # Delivery / handoff verbs (general oral commitments).
    r"скину|скинет|скинем|отдам|отдаст|отдадим|"
    r"выложу|выложит|выложим|переложу|переложит|переложим|"
    r"кину|кинет|кинем|допилю|допилит|допилим|"
    r"свернём|свернем|свернёт|свернет|"
    r"вернусь|вернёмся|вернемся|вернутся|"
    r"ответственный|задача|"
    r"i'?ll\s+(?:take|prepare|make|do|own|grab|ship|draft|send|post|upload|move)|"
    r"i\s+will\s+(?:take|prepare|make|do|own|grab|ship|draft|send|post|upload|move)|"
    r"will\s+(?:take|prepare|draft|own|grab|ship|send|post)"
    r")\b[:\s,—-]*(.+)"
)
_IMPLICIT_ACTION_RE = re.compile(
    r"(?i)(?:^|\b)(?:"
    r"(?:нужно|надо|нужен|нужна|нужны|требуется|просим)\b[:\s,—-]*(?P<body>.+)"
    r"|пусть\s+(?P<assignee>[А-ЯЁA-Z][\w\-]+)\s+(?P<body2>.+)"
    r")"
)
# «смету скину…» / «ссылку кину утром» — object then 1st-person delivery verb.
# The verb is searched on its own. A leading `.+?` retries every split of a
# long line that never contains the verb and stalls protocol build.
_OBJECT_THEN_VERB_RE = re.compile(
    r"(?i)\b(?P<verb>"
    r"скину|отдам|выложу|переложу|кину|допилю|закрою|отправлю|пришлю"
    r")\b(?P<tail>.*)$"
)
_ADDRESSED_RE = re.compile(
    r"(?i)^(?P<name>[А-ЯЁA-Z][\w\-]+)\s*[—\-–:]\s*"
    r"(?:пожалуйста[, ]*)?(?P<body>.+)"
)
_MULTI_OWNER_RE = re.compile(
    r"(?i)\b(?:я\s+и\s+(?P<other>[А-ЯЁA-Z][\w\-]+)|мы\s+с(?:о)?\s+(?P<other2>[А-ЯЁA-Z][\w\-]+)|"
    r"на\s+мне\s+с(?:о)?\s+(?P<other3>[А-ЯЁA-Z][\w\-]+)|"
    r"мы\s+вдвоём\s+с(?:о)?\s+(?P<other4>[А-ЯЁA-Z][\w\-]+)|"
    r"мы\s+с(?:о)?\s+(?P<other5>[А-ЯЁA-Z][\w\-]+)\s+вдвоём)\s+"
    r"(?P<verb>возьм\w+|сделаем|подготовим|допилим|закроем|накроем|сверн[её]м|"
    r"вернёмся|вернемся|выложим|отдадим)\b[:\s,—-]*(?P<body>.+)?"
)
_ON_ME_PAIR_RE = re.compile(
    r"(?i)\bна\s+мне\s+с(?:о)?\s+(?P<other>[А-ЯЁA-Z][\w\-]+)\s+(?P<body>.+)"
)
_ASK_TO_RE = re.compile(r"(?i)\b(?:ask|have)\s+(?P<name>[A-Z][\w\-]+)\s+to\s+(?P<body>.+)")
_DELEGATE_RE = re.compile(
    r"(?i)\b(?:поручаем|поручим|делегируем)\s+(?:это\s+)?(?P<name>[А-ЯЁA-Z][\w\-]+)\w*\b"
    r"[:\s,—-]*(?P<body>.+)?"
)
# Require comma/vocative pause after the name so «Маша с Петей …» is not eaten.
_ADDRESS_IMPERATIVE_RE = re.compile(
    r"(?i)^(?:слушай[, ]*)?(?:ну[, ]*)?(?:возьми\s+ты[, ]*)?(?P<name>[А-ЯЁA-Z][\w\-]+)\s*,\s*"
    r"(?:пожалуйста[, ]*)?(?P<body>.+)"
)
_JOINT_OWNER_RE = re.compile(
    r"(?i)\bсовместно\s+со?\s+(?P<other>[А-ЯЁA-Z][\w\-]+)\s+"
    r"(?P<verb>сделаем|возьмём|возьмем|подготовим)\b[:\s,—-]*(?P<body>.+)"
)
_EN_PAIR_OWNER_RE = re.compile(
    r"(?i)\b(?P<a>[A-Z][\w\-]+)\s+and\s+I\s+will\s+(?:jointly\s+)?"
    r"(?P<verb>prepare|take|make|do|draft)\b[:\s,—-]*(?P<body>.+)"
)
_WITH_OWNER_RE = re.compile(
    r"(?i)\b(?P<a>[А-ЯЁA-Z][\w\-]+)\s+с(?:о)?\s+(?P<b>[А-ЯЁA-Z][\w\-]+)\s+"
    r"(?P<verb>возьм\w+|сдела\w+|подготов\w+|провер\w+)\b[:\s,—-]*(?P<body>.+)"
)
_THIRD_PERSON_RE = re.compile(
    r"(?i)^(?P<name>[А-ЯЁA-Z][\w\-]+)\s+"
    r"(?P<verb>возьм[её]т|возьмет|сделает|подготовит|проверит|отправит|"
    r"подхватит|пришлёт|пришлет|соберёт|соберет)\b"
    r"[:\s,—-]*(?P<body>.+)"
)
_INDEFINITE_OWNER_RE = re.compile(
    r"(?i)\b("
    r"кто-нибудь|кто\-то|кто\s+нибудь|someone|somebody|anybody|"
    r"can\s+someone|дежурный|поддержка|отдел\s+\w+|team\s+\w+"
    r")\b"
)
_ACTION_CANCEL_RE = re.compile(
    r"(?i)\b("
    r"не\s+делаем|снимаем(?:\s+задач\w*)?|отменяем\s+задач|"
    r"we\s+(?:drop|cancel)|cancel(?:ling)?\s+(?:the\s+)?task"
    r")\b"
)
_STATUS_DONE_RE = re.compile(
    r"(?i)\b(сделано|закрыто|готово|закрыли|выполнили|done|completed|finished)\b"
)
_QUESTION_RE = re.compile(r"(?i)\b(вопрос|открытый вопрос|нужно уточнить|остаётся)\b[:\s,—-]*(.+)")
_DEADLINE_RE = re.compile(
    r"(?i)\b("
    r"(?:до|срок|к|на)\s+"
    r"(?:"
    r"\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?"
    r"|\d{1,2}:\d{2}"
    r"|конца\s+(?:недели|дня|месяца)"
    r"|(?:понедельника|вторника|среды|четверга|пятницы|субботы|воскресенья)"
    r"|(?:понедельник|вторник|среду|среде|четверг|пятницу|пятнице|субботу|воскресенье)"
    r"|завтра|послезавтра|утра|вечера"
    r")"
    r"|через\s+(?:две\s+недели|неделю|\d+\s+недел\w*|\d+\s+дня|\d+\s+дней)"
    r"|к\s+концу\s+(?:месяца|недели|квартала)"
    r"|до\s+конца\s+(?:месяца|недели|квартала|дня)"
    r"|до\s+\d{1,2}(?:[./]\d{1,2}|\s+\d{1,2})?(?:\s*числа)?"
    r"|к\s+\d{1,2}(?:\s*числ\w*)?"
    r"|by\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"|by\s+\d{1,2}(?:[./]\d{1,2})?"
    r"|by\s+evening|by\s+tomorrow"
    r"|in\s+\d+\s+weeks?"
    r"|каждый\s+\w+\s+с\s+\d{1,2}[./]\d{1,2}"
    r")\b"
)
_TOPIC_MARKER_RE = re.compile(
    r"(?i)\b(тема(?:\s+встречи)?|начинаем|открываем|фокус)\b[:\s,—-]*(.+)"
)
_WHO_WILL_RE = re.compile(r"(?i)\bкто\s+возьм")
_HEDGE_RE = re.compile(
    r"(?i)\b("
    r"как будто|в теории|можно было бы|если бы|бы\s+взять|"
    r"надо\s+бы|нужно\s+бы|хотелось\s+бы|"
    r"это\s+шутка|шутка|прикол|кек|не\s+беру|но\s+рано|фантази|"
    r"гипотетически|предположим|если\s+представим|в\s+шутку|"
    r"hypothetically|that'?s\s+a\s+joke|in\s+theory|we\s+could\s+pick"
    r")\b"
)
_NEGATION_RE = re.compile(
    r"(?i)\b("
    r"не\s+будем(?:\s+делать)?|не\s+делаем|не\s+будем\s+брать|"
    r"не\s+решаем|не\s+принимаем|отказываемся|"
    r"we\s+(?:won'?t|will\s+not)|no\s+decisions"
    r")\b"
)
_PAST_MEETING_RE = re.compile(
    r"(?i)\b("
    r"на\s+прошлой\s+встрече|в\s+прошлый\s+раз|раньше\s+решили|"
    r"как\s+мы\s+уже\s+решали|по\s+итогам\s+прошлой|"
    r"last\s+meeting|previously\s+we\s+decided"
    r")\b"
)
_QUOTED_SPAN_RE = re.compile(r"[«\"]([^»\"]+)[»\"]")
_CANCEL_RE = re.compile(
    r"(?i)\b("
    r"отменяем|отменить|отмена|пересматриваем|пересмотр|сто\s*п[,!]?\s*отменяем|"
    r"передумали|changed\s+our\s+mind|we\s+cancel|cancel\b"
    r")\b"
)
# Non-greedy phonetic fixes: do not swallow a following glued token (chenджлог).
_PHONETIC_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)падгатовл(?:ю|у)?"), "подготовлю"),
    (re.compile(r"(?i)зделаю"), "сделаю"),
    (re.compile(r"(?i)вазьму"), "возьму"),
    (re.compile(r"(?i)чендж-?лог|ченджлог"), "changelog"),
    (re.compile(r"(?i)смоук|смок(?![а-яА-Я])"), "smoke"),
    (re.compile(r"(?i)хотфикс"), "hotfix"),
    (re.compile(r"(?i)чятниц\w*"), "пятницы"),
    (re.compile(r"(?i)пятна\s*цатого"), "15"),
    (re.compile(r"(?i)двенадцатого"), "12"),
    (re.compile(r"(?i)ришили"), "решили"),
    (re.compile(r"(?i)вапрос"), "вопрос"),
]
_ASR_BOUNDARY_MARKERS = (
    "решили",
    "договорились",
    "утвердили",
    "подготовлю",
    "возьму",
    "сделаю",
    "вопрос",
    "changelog",
    "smoke",
    "hotfix",
)
_GLUED_VERB_OBJECT = re.compile(
    r"(?i)(?P<verb>подготовлю|возьму|сделаю|напишу)(?P<obj>changelog|smoke|hotfix)"
)
_NUMBER_WORD_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\bтри\s+тысячи\b"), "3000"),
    (re.compile(r"(?i)\bдве\s+тысячи\b"), "2000"),
    (re.compile(r"(?i)\bодну\s+тысячу\b|\bодна\s+тысяча\b"), "1000"),
    (re.compile(r"(?i)\bпять\s+тысяч\b"), "5000"),
    (re.compile(r"(?i)\bк\s+двадцатому(?:\s+числу)?\b"), "к 20 числу"),
    (re.compile(r"(?i)\bдвадцат(?:ого|ому|ое|ый)\b"), "20"),
    (re.compile(r"(?i)\bпятнадцат(?:ого|ому|ое|ый)\b"), "15"),
    (re.compile(r"(?i)\bодин\s+процент\b"), "1%"),
    (re.compile(r"(?i)\bthree\s+thousand\b"), "3000"),
    (re.compile(r"(?i)\btwo\s+thousand\b"), "2000"),
    (re.compile(r"(?i)\bby\s+the\s+twentieth\b"), "by 20"),
]
_THEME_RE = re.compile(r"(?i)\bтема\s+(?P<label>[A-Za-zА-Яа-яЁё0-9]+)\b[:\s—-]*(?P<body>.+)?")
_LINE_TS_RE = re.compile(r"^\[(?P<ts>[^\]]+)\]")
_PUST_PAIR_RE = re.compile(
    r"(?i)(?:^|\b)пусть\s+(?P<a>[А-ЯЁA-Z][\w\-]+)\s+и\s+(?:я|(?P<b>[А-ЯЁA-Z][\w\-]+))\s+"
    r"(?P<body>.+)"
)

# Soft caps: sample evenly across the whole meeting (do not truncate the tail).
_MAX_SUMMARY_SNIPPETS = 6
_MAX_DISCUSSION_POINTS = 24

# Long-meeting filler / session chrome — keep out of discussions & summary.
_FILLER_DISCUSSION_RE = re.compile(
    r"(?i)обсуждение\s+без\s+фиксации|открываем\s+\d+ч|закрываем\s+сессию|"
    r"блок\s+\d+\s*:"
)
_ACTION_LEAD_RE = re.compile(
    r"(?is)^(?:я\s+|мы\s+|i(?:'ll| will)\s+|we(?:'ll| will)\s+)?"
    r"(?:подготовлю|подготовим|возьму|возьмём|сделаю|сделаем|пришлю|отправлю|"
    r"own|prepare|take|draft|make)\s+"
)
# Only strip deadline-like tails — bare «к/до» must not eat «к договору».
_ACTION_DEADLINE_TAIL_RE = re.compile(
    r"(?i)\s*(?:"
    r"(?:до|к|перед|после|by|before|after|within|no later than|"
    r"через|в течение|не позже|к концу)\s+"
    r"(?:\d{1,2}(?:[./]\d{1,2}(?:[./]\d{2,4})?)?|"
    r"понедельник\w*|вторник\w*|сред\w*|четверг\w*|пятниц\w*|суббот\w*|воскресен\w*|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"завтра|послезавтра|сегодня|tonight|tomorrow|"
    r"конц\w*|утр\w*|вечер\w*|обед\w*|next\b|the\b|EOD|COB)"
    r"|EOD\b.*|COB\b.*"
    r").*$"
)


def build_extractive_protocol(
    *,
    transcript_lines: list[str],
    participants: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
    meeting_date: str | None = None,
) -> MeetingProtocol:
    people = []
    for p in participants or []:
        if p.get("scribeLocal") or p.get("scribe_local") or (
            p.get("bot") and (p.get("local") or p.get("isLocal"))
        ):
            continue
        pid = str(p.get("id") or "").strip()
        people.append(
            ProtocolParticipant(
                name=sanitize_display_name(p.get("name"), fallback=pid or "Участник"),
                joined_at=p.get("joined_at"),
                left_at=p.get("left_at"),
            )
        )
    participant_names = [p.name for p in people]
    texts = [ln.strip() for ln in transcript_lines if ln.strip()]
    bodies = [normalize_oral(_normalize_asr(_strip_speaker(t))) for t in texts]
    anchor = parse_meeting_anchor(texts, explicit=meeting_date)

    decisions: list[Decision] = []
    actions: list[ActionItem] = []
    questions: list[str] = []

    theme_buckets: dict[str, list[str]] = {}
    current_theme = "Основное обсуждение"

    for line, body in zip(texts, bodies, strict=True):
        ts = _line_timestamp(line)
        theme_m = _THEME_RE.search(body)
        if theme_m and theme_m.group("label"):
            current_theme = f"Тема {theme_m.group('label')}"
            # Ensure theme bucket exists even when the line is only a decision/action.
            theme_buckets.setdefault(current_theme, [])
            focus = _clean_tail(theme_m.group("body") or "")
            # Drop trailing decision/action verbs from the theme focus snippet.
            focus = re.split(r"(?i)\b(?:решили|подготовлю|возьму|вопрос)\b", focus, maxsplit=1)[
                0
            ].strip(" :,—-")
            if focus and focus not in theme_buckets[current_theme]:
                theme_buckets[current_theme].append(focus)

        if _WHO_WILL_RE.search(body):
            questions.append(body.strip())
            continue

        # Retraction / revision: drop the previous decision before parsing further.
        if _CANCEL_RE.search(body):
            if decisions:
                decisions.pop()
            # Fall through — same line may introduce a replacement decision.

        # Cancel / drop an action item mentioned in this line.
        if _ACTION_CANCEL_RE.search(body):
            actions = _drop_matching_actions(actions, body)
            theme_buckets.setdefault(current_theme, []).append(body)
            continue

        # Status update for previously mentioned work (incl. past-meeting refs).
        if _STATUS_DONE_RE.search(body) and actions:
            actions = _mark_matching_actions_done(actions, body)
            if _PAST_MEETING_RE.search(body):
                theme_buckets.setdefault(current_theme, []).append(body)
                continue

        if _is_non_committing(body):
            if not _is_filler_discussion(body):
                theme_buckets.setdefault(current_theme, []).append(body)
            continue

        m = _DECISION_RE.search(body)
        if m and not _decision_is_quoted_or_past(body):
            decisions.append(
                Decision(
                    text=_clean_tail(m.group(2) or body),
                    decided_by=_speaker_name(line),
                    source_ts=ts,
                )
            )
            continue

        action = _extract_action(line, body, participant_names, anchor=anchor)
        if action is not None:
            polished = _polish_action_what(action.what, deadline=action.deadline)
            if not (polished or "").strip():
                continue
            action = ActionItem(
                what=polished,
                owner=action.owner,
                deadline=action.deadline,
                status=action.status,
                source_ts=action.source_ts or ts,
            )
            actions.append(action)
            continue

        m = _QUESTION_RE.search(body)
        if m:
            questions.append(_clean_tail(m.group(2) or body))
            continue
        if body.rstrip().endswith("?"):
            questions.append(body.strip())
            continue
        if not _is_filler_discussion(body):
            theme_buckets.setdefault(current_theme, []).append(body)

    decisions = _dedupe_decisions(decisions)
    actions = _dedupe_actions(actions)
    # Score then apply precision-first confidence threshold.
    scored: list[ActionItem] = []
    for a in actions:
        conf = score_action(a)
        scored.append(
            ActionItem(
                what=a.what,
                owner=a.owner,
                deadline=a.deadline,
                status=a.status,
                source_ts=a.source_ts,
                confidence=conf,
            )
        )
    actions = filter_actions_by_confidence(scored, threshold=DEFAULT_ACTION_THRESHOLD)
    actions = [a for a in actions if (a.what or "").strip()]
    actions = _sort_actions(actions)
    questions = _dedupe_texts([q for q in questions if (q or "").strip()])

    discussions = _build_theme_discussions(theme_buckets)
    discussion_points = [p for d in discussions for p in d.points]
    topic = _guess_topic(
        texts,
        decisions=decisions,
        actions=actions,
        questions=questions,
        meeting_date=anchor.isoformat(),
    )
    summary = _compose_summary(
        topic=topic,
        decisions=decisions,
        actions=actions,
        questions=questions,
        bodies=bodies,
    )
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
            "themes": list(theme_buckets.keys()),
            "meeting_anchor": anchor.isoformat(),
            "timezone": "Europe/Moscow",
            "action_confidence_threshold": DEFAULT_ACTION_THRESHOLD,
            "confidence_orientation": "precision",
        },
    )


def _normalize_asr(body: str) -> str:
    """Soft ASR cleanup: phonetic swaps + word-boundary inserts around markers."""
    text = body
    for pattern, repl in _PHONETIC_FIXES:
        text = pattern.sub(repl, text)
    text = _GLUED_VERB_OBJECT.sub(r"\g<verb> \g<obj>", text)
    for marker in _ASR_BOUNDARY_MARKERS:
        text = re.sub(rf"(?i)({re.escape(marker)})(?=[А-Яа-яA-Za-z])", r"\1 ", text)
        text = re.sub(rf"(?i)(?<=[А-Яа-яA-Za-z])({re.escape(marker)})", r" \1", text)
    for pattern, repl in _NUMBER_WORD_FIXES:
        text = pattern.sub(repl, text)
    # Common glued digit phrases: одинточкадва → один точка два
    text = re.sub(r"(?i)одинточкадва", "один точка два", text)
    text = re.sub(r"(?i)нуженли", "нужен ли", text)
    text = re.sub(r"(?i)естьли", "есть ли", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_hedged(body: str) -> bool:
    return bool(_HEDGE_RE.search(body))


def _is_non_committing(body: str) -> bool:
    if _is_hedged(body) or _PAST_MEETING_RE.search(body):
        return True
    if _NEGATION_RE.search(body):
        # Positive decision + negated side-clause (e.g. «Решение принято, … не будем»).
        if re.search(r"(?i)\b(?:решение\s+принято|решили|we\s+decided|decided)\b", body):
            return False
        return True
    # Whole-line quote retelling: «решили X» as citation, not a live decision.
    stripped = body.strip()
    if (stripped.startswith("«") and stripped.endswith("»")) or (
        stripped.startswith('"') and stripped.endswith('"')
    ):
        return True
    return False


def _decision_is_quoted_or_past(body: str) -> bool:
    if _PAST_MEETING_RE.search(body):
        return True
    for q in _QUOTED_SPAN_RE.findall(body):
        if _DECISION_RE.search(q) and _DECISION_RE.search(body):
            # Decision only appears inside quotes → ignore.
            outside = _QUOTED_SPAN_RE.sub(" ", body)
            if not _DECISION_RE.search(outside):
                return True
    return False


def _extract_action(
    line: str,
    body: str,
    participant_names: list[str],
    *,
    anchor: date | None = None,
) -> ActionItem | None:
    speaker = _speaker_name(line)
    ts = _line_timestamp(line)
    meet_anchor = anchor if isinstance(anchor, date) else parse_meeting_anchor([line])

    m = _PUST_PAIR_RE.search(body)
    if m:
        a = _match_participant(m.group("a"), participant_names) or m.group("a")
        b_raw = m.group("b")
        b = _match_participant(b_raw, participant_names) or b_raw if b_raw else speaker
        owners = " и ".join(x for x in [a, b] if x)
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=owners,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    # First-person delivery before collective clause on the same line
    # («вернусь с цифрами — мы с X вдвоём накроем…»).
    m = _ACTION_VERB_RE.match(body) or (
        _ACTION_VERB_RE.search(body)
        if re.match(r"(?i)^(?:через|завтра|послезавтра|сегодня|tonight|today|in)\b", body)
        else None
    )
    if m and re.match(
        r"(?i)^(скину|отдам|выложу|переложу|кину|допилю|закрою|вернусь|отправлю|"
        r"пришлю|i'?ll\b|i\s+will\b)",
        m.group(1),
    ):
        what = _clean_tail(m.group(2) or body)
        return ActionItem(
            what=what or body,
            owner=speaker,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m_obj = _OBJECT_THEN_VERB_RE.search(body)
    if m_obj and (m_obj.start() == 0 or not body[m_obj.start() - 1].isspace()):
        m_obj = None
    if m_obj:
        obj = _clean_tail(body[: m_obj.start()])
        tail = _clean_tail(m_obj.group("tail") or "")
        # «ссылку кину…» → object; «… я пришлю ссылку» → tail after verb.
        if re.fullmatch(r"(?i)я|мы|i|we", obj.split()[-1] if obj else "") and tail:
            what = tail
        elif re.search(r"[—–-]", obj) and tail:
            what = tail
        elif 1 <= len(tokens_approx(obj)) <= 4 and not re.search(r"[—–]", obj):
            what = obj
        else:
            what = tail or obj
        if what and len(tokens_approx(what)) >= 1:
            return ActionItem(
                what=what,
                owner=speaker,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )

    m = _MULTI_OWNER_RE.search(body)
    if m:
        other_raw = (
            m.group("other")
            or m.group("other2")
            or m.group("other3")
            or m.group("other4")
            or m.groupdict().get("other5")
        )
        other = (
            _match_participant(other_raw, participant_names)
            or _match_dative(other_raw, participant_names)
            or other_raw
        )
        owners = " и ".join(x for x in [speaker, other] if x)
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=owners,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _ON_ME_PAIR_RE.search(body)
    if m:
        other = (
            _match_participant(m.group("other"), participant_names)
            or _match_dative(m.group("other"), participant_names)
            or m.group("other")
        )
        owners = " и ".join(x for x in [speaker, other] if x)
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=owners,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _ASK_TO_RE.search(body)
    if m:
        name = _match_participant(m.group("name"), participant_names) or m.group("name")
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=name,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _DELEGATE_RE.search(body)
    if m:
        name = (
            _match_participant(m.group("name"), participant_names)
            or _match_dative(m.group("name"), participant_names)
            or m.group("name")
        )
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=name,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _ADDRESS_IMPERATIVE_RE.match(body)
    if m:
        name = _match_participant(m.group("name"), participant_names) or _match_dative(
            m.group("name"), participant_names
        )
        if name and participant_names and name in participant_names:
            return ActionItem(
                what=_clean_tail(m.group("body") or body),
                owner=name,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )

    m = _JOINT_OWNER_RE.search(body)
    if m:
        other = _match_participant(m.group("other"), participant_names) or m.group("other")
        # Dative/instrumental short forms: Настей → Настя
        other = _match_dative(m.group("other"), participant_names) or other
        owners = " и ".join(x for x in [speaker, other] if x)
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=owners,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _EN_PAIR_OWNER_RE.search(body)
    if m:
        other = _match_participant(m.group("a"), participant_names) or m.group("a")
        owners = " и ".join(x for x in [speaker, other] if x)
        return ActionItem(
            what=_clean_tail(m.group("body") or body),
            owner=owners,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    m = _WITH_OWNER_RE.search(body)
    if m:
        a = _match_participant(m.group("a"), participant_names) or _match_dative(
            m.group("a"), participant_names
        )
        b = _match_participant(m.group("b"), participant_names) or _match_dative(
            m.group("b"), participant_names
        )
        # Require known participants so «Совместно с X» is not a false pair.
        if a and b:
            owners = " и ".join(x for x in [a, b] if x)
            return ActionItem(
                what=_clean_tail(m.group("body") or body),
                owner=owners,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )

    m = _THIRD_PERSON_RE.match(body)
    if m:
        name = _match_participant(m.group("name"), participant_names) or _match_dative(
            m.group("name"), participant_names
        )
        if name:
            return ActionItem(
                what=_clean_tail(m.group("body") or body),
                owner=name,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )

    m = _IMPLICIT_ACTION_RE.search(body)
    if m and not re.search(r"(?i)\b(нужен|нужна|нужно|надо)\s+ли\b", body):
        if body.rstrip().endswith("?"):
            return None
        assignee = m.groupdict().get("assignee")
        what = _clean_tail(m.group("body") or m.group("body2") or body)
        soft_need = bool(re.search(r"(?i)\b(нужен|нужна|нужны)\b", body) and not assignee)
        if soft_need and not _find_deadline(body) and not _ACTION_VERB_RE.search(what):
            pass
        else:
            owner = None
            if assignee:
                owner = _match_participant(assignee, participant_names) or assignee
            return ActionItem(
                what=what or body,
                owner=owner,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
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
                r"(?i)\b(пришли|сделай|проверь|подготовь|возьми|обнови|посмотри|закрой)\b",
                what,
            )
        ):
            return ActionItem(
                what=what,
                owner=owner,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )

    m = _ACTION_VERB_RE.search(body)
    if m:
        if re.fullmatch(
            r"(?i)\s*(?:хорошо|ок|окей|принято|ага)[,!]?\s*"
            r"(?:сделаю|возьму|проверю)?[.!]?\s*",
            body,
        ):
            return None
        what = _clean_tail(m.group(2) or body)
        if len(tokens_approx(what)) < 2 and m.group(1).lower() in {
            "задача",
            "ответственный",
        }:
            return None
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
        owner = speaker
        if _INDEFINITE_OWNER_RE.search(body):
            owner = None
        # First-person verbs always bind to speaker even if name appears elsewhere.
        verb = m.group(1).lower()
        if verb.startswith(
            (
                "возьму",
                "сделаю",
                "подготовлю",
                "напишу",
                "проверю",
                "скину",
                "отдам",
                "выложу",
                "переложу",
                "кину",
                "допилю",
                "закрою",
                "вернусь",
                "i",
            )
        ):
            owner = speaker
        return ActionItem(
            what=final_what,
            owner=owner,
            deadline=_deadline_for(body, meet_anchor),
            source_ts=ts,
        )

    # Object-before-verb oral RU: «ссылку кину…», «смету скину…».
    m = _OBJECT_THEN_VERB_RE.search(body)
    if m:
        what = _clean_tail(m.group("obj") or body)
        if len(tokens_approx(what)) >= 1:
            return ActionItem(
                what=what,
                owner=speaker,
                deadline=_deadline_for(body, meet_anchor),
                source_ts=ts,
            )
    return None


def _line_timestamp(line: str) -> str | None:
    m = _LINE_TS_RE.match(line.strip())
    return m.group("ts") if m else None


def _sort_actions(items: list[ActionItem]) -> list[ActionItem]:
    return sorted(
        items,
        key=lambda a: (
            (a.owner or "").casefold(),
            (a.deadline or ""),
            (a.what or "").casefold(),
        ),
    )


def _is_substantive_point(point: str) -> bool:
    """Drop empty / whitespace / tiny ASR fragments from discussion bullets."""
    text = (point or "").strip()
    if not text:
        return False
    words = [w for w in text.split() if w]
    return len(words) >= 2 and len(text) >= 4


def _build_theme_discussions(buckets: dict[str, list[str]]) -> list[Discussion]:
    if not buckets:
        return []
    discussions: list[Discussion] = []
    # Prefer named themes first, keep order of first appearance.
    for title, points in buckets.items():
        raw = list(points) if points else [f"блок «{title}»"]
        pts = [p for p in raw if _is_substantive_point(p)]
        if not pts:
            continue
        sampled = _even_sample(pts, max(4, _MAX_DISCUSSION_POINTS // max(1, len(buckets))))
        if sampled:
            discussions.append(Discussion(title=title, points=sampled))
    # Cap total points across themes.
    total = sum(len(d.points) for d in discussions)
    if total <= _MAX_DISCUSSION_POINTS:
        return discussions
    # Shrink evenly if over budget.
    out: list[Discussion] = []
    for d in discussions:
        keep = max(1, round(len(d.points) * _MAX_DISCUSSION_POINTS / total))
        out.append(Discussion(title=d.title, points=d.points[:keep]))
    return out


def _match_dative(name: str, names: list[str]) -> str | None:
    """Map short dative/instrumental-like forms (Илье/Настей → Илья/Настя)."""
    stem = (name or "").lower().rstrip("еуамийо")
    if len(stem) < 3:
        return None
    for full in names:
        if full.lower().startswith(stem[: max(3, len(stem) - 1)]):
            return full
    return None


def _find_deadline(body: str) -> str | None:
    return find_deadline_span(body) or (
        _DEADLINE_RE.search(body).group(0) if _DEADLINE_RE.search(body) else None
    )


def _deadline_for(body: str, anchor: date) -> str | None:
    raw = _find_deadline(body)
    if raw:
        return enrich_deadline_label(raw, anchor=anchor, context=body)
    # Span miss but body still resolvable (defensive).
    from jazz_scribe.llm.deadlines import resolve_deadline

    resolved = resolve_deadline(body, anchor=anchor)
    return f"→ {resolved}" if resolved else None


def _mentions_action(body: str, what: str) -> bool:
    if _near_dup(what, body):
        return True
    hay = normalize_simple(body)
    for tok in _norm_tokens(what):
        if len(tok) < 4:
            continue
        # Soft stem: RU inflection / EN plural — prefix match ≥4 chars.
        stem = tok[: max(4, len(tok) - 2)]
        if stem in hay or tok in hay:
            return True
    return False


def _drop_matching_actions(items: list[ActionItem], body: str) -> list[ActionItem]:
    return [item for item in items if not _mentions_action(body, item.what)]


def _mark_matching_actions_done(items: list[ActionItem], body: str) -> list[ActionItem]:
    out: list[ActionItem] = []
    for item in items:
        if _mentions_action(body, item.what):
            out.append(
                ActionItem(
                    what=item.what,
                    owner=item.owner,
                    deadline=item.deadline,
                    status="done",
                    source_ts=item.source_ts,
                )
            )
        else:
            out.append(item)
    return out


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
    text = re.sub(r"(?i)^(да|ну|ээ+|а)\s+", "", text).strip()
    return text


def _is_filler_discussion(body: str) -> bool:
    return bool(_FILLER_DISCUSSION_RE.search(body or ""))


def _polish_action_what(what: str, *, deadline: str | None = None) -> str:
    """Drop leading commitment chrome and deadline tails already stored separately."""
    text = _clean_tail(what)
    text = _ACTION_LEAD_RE.sub("", text, count=1).strip(" :,—-")
    if deadline:
        dl = deadline.strip()
        exact = re.sub(rf"(?i)[,;\s]*{re.escape(dl)}\s*[.!?]*$", "", text).strip(" :,—-")
        text = exact if exact else _ACTION_DEADLINE_TAIL_RE.sub("", text).strip(" :,—-")
    # Avoid empty what after polish.
    return text or _clean_tail(what)


def _compose_summary(
    *,
    topic: str,
    decisions: list[Decision],
    actions: list[ActionItem],
    questions: list[str],
    bodies: list[str],
) -> str:
    """Compact human-readable summary — prefer structured facts over transcript echo."""
    parts: list[str] = []
    # Neutral fallback topics should not dominate the summary sentence.
    topic_clean = (topic or "").strip()
    neutral_topic = topic_clean.startswith("Встреча ") or topic_clean == "Без выявленной темы"
    if topic_clean and not neutral_topic:
        parts.append(f"Тема — {topic_clean.rstrip('.')}.")
    for d in decisions[:3]:
        text = (d.text or "").strip()
        if text:
            parts.append(f"Решили {text.rstrip('.')}.")
    for a in actions[:4]:
        what = (a.what or "").strip()
        if not what:
            continue
        who = a.owner or "без исполнителя"
        parts.append(f"{who}: {what.rstrip('.')}.")
    for q in questions[:2]:
        qq = (q or "").strip()
        if qq:
            parts.append(f"Вопрос — {qq.rstrip('?')}?")
    if parts:
        return " ".join(parts)
    sample = _even_sample(
        [
            b
            for b in bodies
            if not _is_filler_discussion(b) and _is_substantive_point(b)
        ],
        _MAX_SUMMARY_SNIPPETS,
    )
    return " ".join(sample) if sample else "Транскрипт пуст."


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
        prev = out[dup_i]
        out[dup_i] = ActionItem(
            what=prev.what if len(prev.what) >= len(item.what) else item.what,
            owner=prev.owner or item.owner,
            deadline=prev.deadline or item.deadline,
            status=prev.status,
            source_ts=prev.source_ts or item.source_ts,
        )
    return out


def _near_dup(a: str, b: str, threshold: float = 0.55) -> bool:
    ta = _norm_tokens(a)
    tb = _norm_tokens(b)
    if not ta or not tb:
        return normalize_simple(a) == normalize_simple(b)
    inter = len(ta & tb)
    union = len(ta | tb)
    return (inter / union) >= threshold


def _norm_tokens(text: str) -> set[str]:
    from jazz_scribe.llm.morphology import lemma

    raw = tokens_approx(normalize_simple(text))
    out: set[str] = set()
    for t in raw:
        if t in {"да", "ну", "я", "а", "и", "в", "на", "по"}:
            continue
        # Collapse date-like tokens: 12.12 / 12 → 12
        if re.fullmatch(r"\d{1,2}(?:[./]\d{1,2})?", t):
            out.add(t.split(".")[0].split("/")[0])
            continue
        out.add(lemma(t))
    return out


def normalize_simple(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower().replace("ё", "е"))


def _even_sample(items: list[str], k: int) -> list[str]:
    if k <= 0 or not items:
        return []
    if len(items) <= k:
        return list(items)
    if k == 1:
        return [items[len(items) // 2]]
    idxs = [round(i * (len(items) - 1) / (k - 1)) for i in range(k)]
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
    meeting_date: str | None = None,
) -> str:
    for ln in lines[:8]:
        body = _strip_speaker(ln)
        m = _TOPIC_MARKER_RE.search(body)
        if m:
            return _clip(_clean_tail(m.group(2) or body))
    if decisions:
        text = (decisions[0].text or "").strip()
        if text:
            return _clip(text)
    if actions:
        what = (actions[0].what or "").strip()
        if what:
            return _clip(what)
    if questions:
        q = (questions[0] or "").strip()
        if q:
            return _clip(q)
    if not lines:
        return "Встреча без транскрипта"
    # No structured signal — avoid picking a random oral fragment as the title.
    if meeting_date:
        return f"Встреча {meeting_date}"
    return "Без выявленной темы"


def _clip(text: str, limit: int = 80) -> str:
    text = (text or "").strip()
    return (text[:limit] + "...") if len(text) > limit else text


def refine_llm_action_item(
    item: ActionItem,
    *,
    transcript_lines: list[str],
    participants: list[dict[str, Any]] | None,
) -> ActionItem:
    """Rules post-process over an LLM action: owner/deadline from transcript.

    Prefer extractive fields from the best supporting line; fall back to
    deadline enrichment + participant name matching on the LLM payload.
    """
    names = [
        str(p.get("name") or "").strip()
        for p in (participants or [])
        if str(p.get("name") or "").strip()
    ]
    anchor = parse_meeting_anchor(transcript_lines)
    support = _best_support_line(item.what, transcript_lines)
    if support:
        body = normalize_oral(_strip_speaker(support))
        extracted = _extract_action(support, body, names, anchor=anchor)
        if extracted is not None:
            deadline = extracted.deadline or enrich_deadline_label(
                find_deadline_span(item.what) or item.deadline, anchor=anchor
            )
            owner = extracted.owner
            if not owner and item.owner:
                owner = (
                    _match_participant(item.owner, names)
                    or _match_dative(item.owner, names)
                    or item.owner
                )
            what = _polish_action_what(item.what or extracted.what, deadline=deadline)
            return ActionItem(
                what=what,
                owner=owner,
                deadline=deadline,
                status=item.status or extracted.status or "open",
                source_ts=item.source_ts or extracted.source_ts,
                confidence=item.confidence,
            )

    deadline = enrich_deadline_label(
        find_deadline_span(item.what) or find_deadline_span(item.deadline) or item.deadline,
        anchor=anchor,
    )
    owner = item.owner
    if owner:
        owner = _match_participant(owner, names) or _match_dative(owner, names) or owner
    what = _polish_action_what(item.what, deadline=deadline)
    return ActionItem(
        what=what,
        owner=owner,
        deadline=deadline,
        status=item.status or "open",
        source_ts=item.source_ts,
        confidence=item.confidence,
    )


def _best_support_line(what: str, transcript_lines: list[str]) -> str | None:
    """Pick the transcript line that best matches an action `what`."""
    if not what or not transcript_lines:
        return None
    best: str | None = None
    best_score = 0
    needles = [t for t in _norm_tokens(what) if len(t) >= 4]
    if not needles:
        return None
    for line in transcript_lines:
        body = normalize_simple(_strip_speaker(line))
        score = sum(1 for t in needles if t in body or t[: max(4, len(t) - 2)] in body)
        if _near_dup(what, body):
            score += 3
        if score > best_score:
            best_score = score
            best = line
    return best if best_score > 0 else None
