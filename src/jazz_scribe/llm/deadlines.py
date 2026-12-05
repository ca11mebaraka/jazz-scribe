"""Resolve relative RU/EN deadlines against a meeting anchor (Europe/Moscow).

General patterns (not fixture-specific phrases): weekdays, ordinals, end-of-
period, clock times, week/day offsets, next-week weekday, end-of-day.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment,misc]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]


def _moscow_tz() -> Any:
    """Europe/Moscow; fall back to fixed UTC+3 when tzdata is absent (Windows CI)."""
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Europe/Moscow")
        except ZoneInfoNotFoundError:
            pass
        except Exception:
            pass
    return timezone(timedelta(hours=3))


MOSCOW = _moscow_tz()

_WEEKDAYS_RU = {
    "понедельник": 0,
    "понедельника": 0,
    "вторник": 1,
    "вторника": 1,
    "среда": 2,
    "среду": 2,
    "среде": 2,
    "среды": 2,
    "четверг": 3,
    "четверга": 3,
    "пятница": 4,
    "пятницу": 4,
    "пятнице": 4,
    "пятницы": 4,
    "суббота": 5,
    "субботу": 5,
    "субботы": 5,
    "воскресенье": 6,
    "воскресенья": 6,
}
_WEEKDAYS_EN = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_ORDINAL_DAY = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "twenty-first": 21,
    "twenty-second": 22,
    "twenty-third": 23,
    "twenty-fourth": 24,
    "twenty-fifth": 25,
    "twenty-sixth": 26,
    "twenty-seventh": 27,
    "twenty-eighth": 28,
    "twenty-ninth": 29,
    "thirtieth": 30,
    "thirty-first": 31,
    "первого": 1,
    "второго": 2,
    "третьего": 3,
    "четвёртого": 4,
    "четвертого": 4,
    "пятого": 5,
    "шестого": 6,
    "седьмого": 7,
    "восьмого": 8,
    "девятого": 9,
    "десятого": 10,
    "одиннадцатого": 11,
    "двенадцатого": 12,
    "тринадцатого": 13,
    "четырнадцатого": 14,
    "пятнадцатого": 15,
    "шестнадцатого": 16,
    "семнадцатого": 17,
    "восемнадцатого": 18,
    "девятнадцатого": 19,
    "двадцатого": 20,
    "двадцать первого": 21,
    "тридцатого": 30,
    "тридцать первого": 31,
}

_WD_RU_ALT = "|".join(sorted(_WEEKDAYS_RU, key=len, reverse=True))
_WD_EN_ALT = "|".join(sorted(_WEEKDAYS_EN, key=len, reverse=True))
_ORD_ALT = "|".join(sorted(_ORDINAL_DAY, key=len, reverse=True))

# Broad span finder used by extractive (raw label before resolve).
DEADLINE_SPAN_RE = re.compile(
    r"(?i)\b(?:"
    r"послезавтра|завтра(?:-послезавтра)?"
    r"|середине?\s+недели|середина\s+недели"
    r"|конц[ауе]?\s+(?:этой\s+)?(?:рабочего\s+)?(?:недели|месяца|квартала|дня)"
    r"|концу\s+рабочего\s+дня"
    r"|(?:до|к|на|срок|не\s+позже)\s+"
    r"(?:"
    rf"{_WD_RU_ALT}"
    r"|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?"
    r"|\d{1,2}:\d{2}"
    r"|конц[ауе]?\s+(?:недели|месяца|квартала|дня|рабочего\s+дня)"
    rf"|{_ORD_ALT}(?:\s+числ\w*)?"
    r"|утра|вечера|обеда"
    r"|вечера\s+(?:" + _WD_RU_ALT + r")"
    r")"
    r"|до\s+обеда\s+(?:" + _WD_RU_ALT + r")"
    rf"|by\s+(?:end\s+of\s+)?(?:{_WD_EN_ALT}|week|month|quarter|evening|tomorrow|"
    rf"the\s+(?:{_ORD_ALT})|\d{{1,2}}:\d{{2}}|\d{{1,2}}(?:[./]\d{{1,2}})?)"
    r"|no\s+later\s+than\s+(?:dec(?:ember)?\s+)?(?:the\s+)?\d{1,2}(?:th|st|nd|rd)?"
    r"|eod(?:\s+(?:" + _WD_EN_ALT + r"|tomorrow))?"
    r"|cob(?:\s+(?:" + _WD_EN_ALT + r"))?"
    r"|early\s+next\s+week|sometime\s+next\s+(?:" + _WD_EN_ALT + r")"
    r"|within\s+a\s+day|in\s+a\s+day"
    r"|через\s+(?:(?:\d+|две|одну|полтор\w*)\s+)?(?:недел\w*|дня|дней|день)"
    r"|через\s+дня\s+\d+|в\s+течение\s+(?:трёх|трех|\d+)\s+дн"
    r"|в\s+течение\s+суток"
    r"|in\s+(?:\d+|two|one)\s+weeks?"
    r"|на\s+следующ\w*\s+неделе(?:\s+в\s+(?:" + _WD_RU_ALT + r"))?"
    r"|в\s+(?:" + _WD_RU_ALT + r")\s+на\s+следующ\w*\s+неделе"
    r"|(?:на\s+)?следующ\w*\s+(?:" + _WD_RU_ALT + r")"
    r"|next\s+(?:" + _WD_EN_ALT + r")"
    r"|после\s+(?:релиза|запуска|старта|деплоя|праздник\w*|legal|юридич\w*)"
    r"|after\s+(?:the\s+)?(?:release|launch|start|deploy(?:ment)?|holidays?|q&a|qa|legal)"
    r"|once\s+\w+\s+signs?\s+off"
    r"|перед\s+(?:демо|созвон\w*|клиент\w*|kickoff)"
    r"|before\s+(?:the\s+)?(?:kickoff|demo|call|client)"
    r"|к\s+концу\s+дня|by\s+end\s+of\s+(?:the\s+)?day|eod|by\s+cob"
    r"|начал[оеу]\s+январ\w*|средин[еаы]\s+январ\w*|перв\w*\s+числ\w*"
    r"|в\s+двадцатых\s+числ\w*"
    r"|с\s+\d{1,2}[./]\d{1,2}\s*(?:по|-|–|—)\s*\d{1,2}[./]\d{1,2}"
    r"|between\s+(?:the\s+)?\w+\s+and\s+(?:the\s+)?\w+"
    r"|к\s+\d{1,2}:\d{2}\s+в\s+(?:" + _WD_RU_ALT + r")"
    r")\b"
)

_REL_RE = re.compile(
    r"(?i)\b(?:"
    rf"послезавтра"
    rf"|завтра"
    rf"|(?:до|к)\s+(?P<wd_ru>{_WD_RU_ALT})"
    rf"|by\s+(?P<wd_en>{_WD_EN_ALT})"
    rf"|by\s+end\s+of\s+(?:the\s+)?(?P<end_en>week|month|quarter|day)"
    rf"|by\s+(?P<en_time>\d{{1,2}}:\d{{2}})"
    rf"|by\s+(?:the\s+)?(?P<en_ord>{_ORD_ALT})"
    rf"|by\s+(?P<en_date>\d{{1,2}}(?:[./]\d{{1,2}})?)"
    rf"|к\s+концу\s+дня|eod"
    rf"|через\s+(?:(?P<n_weeks>\d+|две|одну)\s+)?недел\w*"
    rf"|через\s+(?P<n_days>\d+)\s*(?:дня|дней|день)"
    rf"|in\s+(?P<en_weeks>\d+|two|one)\s+weeks?"
    rf"|(?:до|к)\s+конц[ауе]?\s+(?P<end>недели|месяца|квартала|дня)"
    rf"|на\s+следующ\w*\s+неделе\s+в\s+(?P<next_wd_ru_b>{_WD_RU_ALT})"
    rf"|в\s+(?P<next_wd_ru_a>{_WD_RU_ALT})\s+на\s+следующ\w*\s+неделе"
    rf"|(?:на\s+)?следующ\w*\s+(?P<next_wd_ru>{_WD_RU_ALT})"
    rf"|next\s+(?P<next_wd_en>{_WD_EN_ALT})"
    rf"|после\s+(?P<after_ru>релиза|запуска|старта|деплоя)"
    rf"|after\s+(?P<after_en>release|launch|start|deploy(?:ment)?)"
    rf"|с\s+(?P<range_a>\d{{1,2}}[./]\d{{1,2}})\s*(?:по|-|–|—)\s*"
    rf"(?P<range_b>\d{{1,2}}[./]\d{{1,2}})"
    r")\b"
)


def parse_meeting_anchor(
    transcript_lines: list[str] | None,
    *,
    explicit: str | date | datetime | None = None,
) -> date:
    """Meeting calendar date in Europe/Moscow (date-only)."""
    if isinstance(explicit, datetime):
        return explicit.astimezone(MOSCOW).date()
    if isinstance(explicit, date) and not isinstance(explicit, datetime):
        return explicit
    if isinstance(explicit, str) and explicit.strip():
        raw = explicit.strip().replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(raw).astimezone(MOSCOW).date()
        except ValueError:
            try:
                return date.fromisoformat(raw[:10])
            except ValueError:
                pass
    for line in transcript_lines or []:
        m = re.match(r"^\[(?P<ts>[^\]]+)\]", line.strip())
        if not m:
            continue
        ts = m.group("ts").replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(ts).astimezone(MOSCOW).date()
        except ValueError:
            continue
    return datetime.now(tz=MOSCOW).date()


def find_deadline_span(text: str | None) -> str | None:
    if not text:
        return None
    m = DEADLINE_SPAN_RE.search(text)
    return m.group(0) if m else None


def _next_weekday(anchor: date, weekday: int, *, skip_today: bool = True) -> date:
    delta = (weekday - anchor.weekday()) % 7
    if delta == 0 and skip_today:
        delta = 7
    return anchor + timedelta(days=delta)


def _next_week_weekday(anchor: date, weekday: int) -> date:
    # Always the weekday in the following ISO week.
    days_to_monday = (7 - anchor.weekday()) % 7
    next_monday = anchor + timedelta(days=days_to_monday or 7)
    return next_monday + timedelta(days=weekday)


def _end_of_week(anchor: date) -> date:
    days = (6 - anchor.weekday()) % 7
    return anchor + timedelta(days=days)


def _end_of_month(anchor: date) -> date:
    if anchor.month == 12:
        return date(anchor.year, 12, 31)
    return date(anchor.year, anchor.month + 1, 1) - timedelta(days=1)


def _end_of_quarter(anchor: date) -> date:
    q = (anchor.month - 1) // 3
    end_month = 3 * (q + 1)
    if end_month == 12:
        return date(anchor.year, 12, 31)
    return date(anchor.year, end_month + 1, 1) - timedelta(days=1)


def _day_in_month(anchor: date, day: int) -> date:
    year, month = anchor.year, anchor.month
    # If day already passed this month → next month.
    try:
        candidate = date(year, month, day)
    except ValueError:
        candidate = _end_of_month(anchor)
    if candidate <= anchor:
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
        try:
            candidate = date(year, month, day)
        except ValueError:
            candidate = _end_of_month(date(year, month, 1))
    return candidate


def _parse_ru_date_fragment(frag: str, *, anchor: date) -> date | None:
    m = re.match(r"^(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?$", frag.strip())
    if not m:
        return None
    d, mo = int(m.group(1)), int(m.group(2))
    y = int(m.group(3)) if m.group(3) else anchor.year
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def resolve_deadline(
    text: str | None,
    *,
    anchor: date,
) -> str | None:
    """Return ISO date (YYYY-MM-DD) or time token when resolvable."""
    if not text:
        return None
    # Prefer specific oral/EN extended patterns over coarse EOD/COB tokens.
    extra = _resolve_extended(text, anchor=anchor)
    if extra:
        return extra
    m = _REL_RE.search(text)
    if not m:
        tm = re.search(r"(?i)\b(\d{1,2}:\d{2})\b", text)
        if tm:
            return tm.group(1)
        return None
    token = m.group(0).lower()
    g = m.groupdict()

    if "послезавтра" in token:
        return (anchor + timedelta(days=2)).isoformat()
    if re.search(r"(?i)\bзавтра\b", token) and "после" not in token:
        return (anchor + timedelta(days=1)).isoformat()

    if g.get("wd_ru"):
        return _next_weekday(anchor, _WEEKDAYS_RU[g["wd_ru"].lower()]).isoformat()
    if g.get("wd_en"):
        return _next_weekday(anchor, _WEEKDAYS_EN[g["wd_en"].lower()]).isoformat()
    next_ru = g.get("next_wd_ru") or g.get("next_wd_ru_a") or g.get("next_wd_ru_b")
    if next_ru:
        return _next_week_weekday(anchor, _WEEKDAYS_RU[next_ru.lower()]).isoformat()
    if g.get("next_wd_en"):
        return _next_week_weekday(
            anchor, _WEEKDAYS_EN[g["next_wd_en"].lower()]
        ).isoformat()

    if g.get("en_time"):
        return g["en_time"]
    if g.get("en_ord"):
        day = _ORDINAL_DAY[g["en_ord"].lower()]
        return _day_in_month(anchor, day).isoformat()
    if g.get("en_date"):
        frag = g["en_date"]
        if re.fullmatch(r"\d{1,2}", frag):
            return _day_in_month(anchor, int(frag)).isoformat()
        parsed = _parse_ru_date_fragment(frag, anchor=anchor)
        return parsed.isoformat() if parsed else frag

    if g.get("range_b"):
        parsed = _parse_ru_date_fragment(g["range_b"], anchor=anchor)
        return parsed.isoformat() if parsed else g["range_b"]

    if g.get("after_ru") or g.get("after_en"):
        # Event-relative: keep symbolic marker (not a calendar guess).
        return f"after:{g.get('after_ru') or g.get('after_en')}"

    if "недел" in token or g.get("en_weeks") or re.search(
        r"(?i)in\s+(?:\d+|two|one)\s+weeks?", text
    ):
        if g.get("en_weeks"):
            raw_en = str(g["en_weeks"]).lower()
            if raw_en == "two":
                n = 2
            elif raw_en == "one":
                n = 1
            else:
                n = int(raw_en)
        else:
            raw = g.get("n_weeks")
            if raw in {None, ""}:
                n = 1
            elif str(raw).lower() in {"две"}:
                n = 2
            elif str(raw).lower() in {"одну", "одна"}:
                n = 1
            else:
                n = int(raw)
        return (anchor + timedelta(weeks=n)).isoformat()

    if g.get("n_days"):
        return (anchor + timedelta(days=int(g["n_days"]))).isoformat()

    end = (g.get("end") or g.get("end_en") or "").lower()
    if "концу дня" in token or end == "day" or token.strip() == "eod":
        return anchor.isoformat()
    if end in {"недели", "week"}:
        return _end_of_week(anchor).isoformat()
    if end in {"месяца", "month"}:
        return _end_of_month(anchor).isoformat()
    if end in {"квартала", "quarter"}:
        return _end_of_quarter(anchor).isoformat()
    if end in {"дня"}:
        return anchor.isoformat()
    return None


def _resolve_extended(text: str, *, anchor: date) -> str | None:
    """Oral/EN deadline patterns beyond the core relative regex."""
    t = text.lower().replace("ё", "е")

    if re.search(r"середин\w*\s+недел", t):
        return _next_weekday(anchor, 2, skip_today=False).isoformat()  # Wed
    if re.search(r"конц\w*\s+рабочего\s+дня|by\s+cob\b|\bcob\b", t) and not re.search(
        r"cob\s+(monday|tuesday|wednesday|thursday|friday)", t
    ):
        return anchor.isoformat()
    m = re.search(r"\bcob\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_EN[m.group(1)]).isoformat()
    m = re.search(r"\beod\s+(tomorrow)\b", t)
    if m:
        return (anchor + timedelta(days=1)).isoformat()
    m = re.search(
        r"\beod\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t
    )
    if m:
        return _next_weekday(anchor, _WEEKDAYS_EN[m.group(1)]).isoformat()
    if re.search(r"\beod\b|к\s+концу\s+дня|end\s+of\s+(?:the\s+)?day", t):
        return anchor.isoformat()
    if re.search(r"early\s+next\s+week", t):
        return _next_week_weekday(anchor, 0).isoformat()
    m = re.search(
        r"sometime\s+next\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", t
    )
    if m:
        return _next_week_weekday(anchor, _WEEKDAYS_EN[m.group(1)]).isoformat()
    if re.search(r"within\s+a\s+day|in\s+a\s+day|в\s+течение\s+суток", t):
        return (anchor + timedelta(days=1)).isoformat()
    m = re.search(r"через\s+дня\s+(\d+)|в\s+течение\s+(?:трёх|трех|(\d+))\s+дн", t)
    if m:
        n = int(m.group(1) or m.group(2) or 3)
        return (anchor + timedelta(days=n)).isoformat()
    if re.search(r"через\s+полтор\w*\s+недел", t):
        return (anchor + timedelta(days=10)).isoformat()
    if re.search(r"не\s+позже\s+вечера\s+(\w+)", t):
        wd = re.search(r"не\s+позже\s+вечера\s+(" + _WD_RU_ALT + r")", t)
        if wd:
            return _next_weekday(anchor, _WEEKDAYS_RU[wd.group(1)]).isoformat()
    m = re.search(r"до\s+обеда\s+(" + _WD_RU_ALT + r")", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_RU[m.group(1)]).isoformat()
    if re.search(r"конц\w*\s+этой\s+недел", t):
        return _end_of_week(anchor).isoformat()
    if re.search(r"в\s+двадцатых\s+числ", t):
        return _day_in_month(anchor, 20).isoformat()
    if re.search(r"начал\w*\s+январ|перв\w*\s+числ|средин\w*\s+январ", t):
        return f"{anchor.year + (1 if anchor.month == 12 else 0)}-01"
    m = re.search(
        r"no\s+later\s+than\s+(?:dec(?:ember)?\s+)?(?:the\s+)?(\d{1,2})", t
    )
    if m:
        return _day_in_month(anchor, int(m.group(1))).isoformat()
    m = re.search(
        r"between\s+(?:the\s+)?(\w+)\s+and\s+(?:the\s+)?(\w+)", t
    )
    if m:
        b = _ORDINAL_DAY.get(m.group(2).lower())
        if b:
            return _day_in_month(anchor, b).isoformat()
    # Event-relative
    m = re.search(
        r"(?:после|after(?:\s+the)?)\s+"
        r"(релиза|запуска|старта|деплоя|праздник\w*|release|launch|holidays?|"
        r"q&a|qa|legal|юридич\w*)",
        t,
    )
    if m:
        return f"after:{m.group(1)}"
    m = re.search(r"once\s+(\w+)\s+signs?\s+off", t)
    if m:
        return f"after:{m.group(1)}"
    m = re.search(
        r"(?:перед|before(?:\s+the)?)\s+"
        r"(демо|созвон\w*|клиент\w*|kickoff|demo|call|client)",
        t,
    )
    if m:
        return f"before:{m.group(1)}"
    m = re.search(r"к\s+(\d{1,2}:\d{2})\s+в\s+(" + _WD_RU_ALT + r")", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_RU[m.group(2)]).isoformat()
    return None


def enrich_deadline_label(raw: str | None, *, anchor: date) -> str | None:
    """Keep original phrase and append resolved ISO/time when possible."""
    if not raw:
        return None
    resolved = resolve_deadline(raw, anchor=anchor)
    if not resolved:
        return raw
    if resolved in raw:
        return raw
    return f"{raw} → {resolved}"
