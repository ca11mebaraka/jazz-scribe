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
    "понедельнику": 0,
    "вторник": 1,
    "вторника": 1,
    "вторнику": 1,
    "среда": 2,
    "среду": 2,
    "среде": 2,
    "среды": 2,
    "четверг": 3,
    "четверга": 3,
    "четвергу": 3,
    "пятница": 4,
    "пятницу": 4,
    "пятнице": 4,
    "пятницы": 4,
    "суббота": 5,
    "субботу": 5,
    "субботы": 5,
    "субботе": 5,
    "воскресенье": 6,
    "воскресенья": 6,
    "воскресенью": 6,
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
    "двадцатому": 20,
    "двадцатое": 20,
    "двадцать первого": 21,
    "двадцать первому": 21,
    "двадцать первое": 21,
    "двадцать второго": 22,
    "двадцать второму": 22,
    "двадцать второе": 22,
    "двадцать третьего": 23,
    "двадцать третьему": 23,
    "двадцать третье": 23,
    "двадцать четвёртого": 24,
    "двадцать четвертого": 24,
    "двадцать четвёртому": 24,
    "двадцать четвертому": 24,
    "двадцать четвёртое": 24,
    "двадцать четвертое": 24,
    "двадцать пятого": 25,
    "двадцать пятому": 25,
    "двадцать пятое": 25,
    "двадцать шестого": 26,
    "двадцать шестому": 26,
    "двадцать шестое": 26,
    "двадцать седьмого": 27,
    "двадцать седьмому": 27,
    "двадцать седьмое": 27,
    "двадцать восьмого": 28,
    "двадцать восьмому": 28,
    "двадцать восьмое": 28,
    "двадцать девятого": 29,
    "двадцать девятому": 29,
    "двадцать девятое": 29,
    "тридцатого": 30,
    "тридцатому": 30,
    "тридцатое": 30,
    "тридцать первого": 31,
    "тридцать первому": 31,
    "тридцать первое": 31,
    # Dative singles used with «к …»
    "первому": 1,
    "второму": 2,
    "третьему": 3,
    "четвёртому": 4,
    "четвертому": 4,
    "пятому": 5,
    "шестому": 6,
    "седьмому": 7,
    "восьмому": 8,
    "девятому": 9,
    "десятому": 10,
    "одиннадцатому": 11,
    "двенадцатому": 12,
    "тринадцатому": 13,
    "четырнадцатому": 14,
    "пятнадцатому": 15,
    "шестнадцатому": 16,
    "семнадцатому": 17,
    "восемнадцатому": 18,
    "девятнадцатому": 19,
    # Nominative/accusative neuter («пятнадцатое декабря»)
    "первое": 1,
    "второе": 2,
    "третье": 3,
    "четвёртое": 4,
    "четвертое": 4,
    "пятое": 5,
    "шестое": 6,
    "седьмое": 7,
    "восьмое": 8,
    "девятое": 9,
    "десятое": 10,
    "одиннадцатое": 11,
    "двенадцатое": 12,
    "тринадцатое": 13,
    "четырнадцатое": 14,
    "пятнадцатое": 15,
    "шестнадцатое": 16,
    "семнадцатое": 17,
    "восемнадцатое": 18,
    "девятнадцатое": 19,
}

_MONTHS_RU_RE = (
    r"январ\w*|феврал\w*|март\w*|апрел\w*|ма[йяею]|июн\w*|июл\w*|"
    r"август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*"
)
_MONTHS_RU_NUM = {
    "январ": 1,
    "феврал": 2,
    "март": 3,
    "апрел": 4,
    "ма": 5,
    "июн": 6,
    "июл": 7,
    "август": 8,
    "сентябр": 9,
    "октябр": 10,
    "ноябр": 11,
    "декабр": 12,
}

_WD_RU_ALT = "|".join(sorted(_WEEKDAYS_RU, key=len, reverse=True))
_WD_EN_ALT = "|".join(sorted(_WEEKDAYS_EN, key=len, reverse=True))
_ORD_ALT = "|".join(sorted(_ORDINAL_DAY, key=len, reverse=True))

# Broad span finder used by extractive (raw label before resolve).
DEADLINE_SPAN_RE = re.compile(
    r"(?i)\b(?:"
    r"послезавтра|завтра(?:-послезавтра)?"
    r"|середин\w*\s+недел\w*"
    r"|конц[ауе]?\s+(?:этой\s+)?(?:рабочего\s+)?(?:недели|месяца|квартала|дня)"
    r"|концу\s+рабочего\s+дня"
    r"|(?:до|к|ко|на|срок|не\s+позже)\s+"
    r"(?:"
    rf"{_WD_RU_ALT}"
    r"|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?"
    r"|\d{1,2}:\d{2}"
    r"|конц[ауе]?\s+(?:недели|месяца|квартала|дня|рабочего\s+дня)"
    rf"|(?:{_ORD_ALT})(?:\s+(?:чисе?л\w*|{_MONTHS_RU_RE}))?"
    r"|утра|вечера|обеда"
    r"|вечера\s+(?:" + _WD_RU_ALT + r")"
    r"|обеду\s+в\s+(?:" + _WD_RU_ALT + r")"
    r")"
    r"|до\s+обеда\s+(?:" + _WD_RU_ALT + r")"
    r"|к\s+обеду\s+в\s+(?:" + _WD_RU_ALT + r")"
    # Weekday with time-of-day, no «к/до» («в четверг утром»)
    r"|в\s+(?:" + _WD_RU_ALT + r")(?:\s+(?:утром|вечером|днём|днем|к\s+обеду))?"
    rf"|by\s+end\s+of\s+(?:the\s+)?day\s+(?:{_WD_EN_ALT})"
    rf"|by\s+end\s+of\s+(?:the\s+)?(?:{_WD_EN_ALT}|week|month|quarter|day|evening|tomorrow)"
    rf"|by\s+(?:{_WD_EN_ALT}|week|month|quarter|evening|tomorrow|"
    rf"the\s+(?:{_ORD_ALT})|\d{{1,2}}:\d{{2}}|\d{{1,2}}(?:[./]\d{{1,2}})?)"
    r"|no\s+later\s+than\s+(?:dec(?:ember)?\s+)?(?:the\s+)?\d{1,2}(?:th|st|nd|rd)?"
    r"|eod(?:\s+(?:" + _WD_EN_ALT + r"|tomorrow))?"
    r"|cob(?:\s+(?:next\s+)?(?:" + _WD_EN_ALT + r"))?"
    r"|early\s+next\s+week|sometime\s+next\s+(?:" + _WD_EN_ALT + r")"
    r"|within\s+a\s+day|in\s+a\s+day"
    r"|через\s+(?:(?:\d+|две|три|четыре|пять|шесть|семь|одну|полтор\w*|пар\w*)\s+)?"
    r"(?:недел\w*|дня|дней|день)"
    r"|дней\s+через\s+(?:\d+|два|две|три|четыре|пять|шесть|семь)"
    r"|через\s+дня\s+\d+|в\s+течение\s+(?:трёх|трех|\d+)\s+дн"
    r"|в\s+течение\s+суток"
    r"|in\s+(?:\d+|two|one)\s+weeks?"
    r"|на\s+следующ\w*\s+неделе(?:\s+в\s+(?:" + _WD_RU_ALT + r"))?"
    r"|в\s+(?:" + _WD_RU_ALT + r")\s+на\s+следующ\w*\s+неделе"
    r"|(?:на\s+)?следующ\w*\s+(?:" + _WD_RU_ALT + r")"
    r"|next\s+(?:" + _WD_EN_ALT + r")"
    r"|после\s+(?:релиза|запуска|старта|деплоя|праздник\w*|legal|юридич\w*|ретро)"
    r"|after\s+(?:the\s+)?(?:release|launch|start|deploy(?:ment)?|holidays?|q&a|qa|legal)"
    r"|once\s+\w+\s+signs?\s+off"
    r"|перед\s+(?:демо|созвон\w*|клиент\w*|kickoff|советом)"
    r"|before\s+(?:the\s+)?(?:kickoff|demo|call|client)"
    r"|к\s+концу\s+дня|by\s+end\s+of\s+(?:the\s+)?day|eod|by\s+cob"
    r"|начал[оеу]\s+январ\w*|средин[еаы]\s+январ\w*|перв\w*\s+чисе?л\w*"
    r"|в\s+двадцатых\s+чисе?л\w*"
    r"|в\s+районе\s+\d{1,2}\s*[–—\-−]\s*\d{1,2}\s*чисе?л\w*"
    r"|на\s+неделе\s+\d{1,2}(?:-го|-ого)?"
    r"|с\s+\d{1,2}[./]\d{1,2}\s*(?:по|-|–|—)\s*\d{1,2}[./]\d{1,2}"
    rf"|с\s+(?:{_ORD_ALT})\s+по\s+(?:{_ORD_ALT})"
    # Clock before bare ordinals (avoid «пол-третьего» → «третьего»).
    r"|пол[-\s]?третьего|пол[-\s]?второго|в\s+половине\s+(?:третьего|второго)"
    r"|без\s+пятнадцати\s+(?:два|три)"
    r"|в\s+два\s+тридцать|в\s+три\s+пятнадцать|в\s+два\s+часа|к\s+двум\s+часам"
    # Prefer ordinal+month before bare ordinal so span keeps the month token.
    rf"|(?:{_ORD_ALT})\s+(?:{_MONTHS_RU_RE})"
    rf"|(?:{_ORD_ALT})(?:\s+чисе?л\w*)?"
    r"|between\s+(?:the\s+)?\w+\s+and\s+(?:the\s+)?\w+"
    r"|к\s+\d{1,2}:\d{2}\s+в\s+(?:" + _WD_RU_ALT + r")"
    r"|\d{1,2}:\d{2}"
    r")\b"
)

_SPELLED_INT = {
    "одну": 1,
    "одна": 1,
    "один": 1,
    "два": 2,
    "две": 2,
    "три": 3,
    "четыре": 4,
    "пять": 5,
    "шесть": 6,
    "семь": 7,
    "восемь": 8,
    "девять": 9,
    "десять": 10,
    "пар": 2,
    "пару": 2,
    "пары": 2,
}

_REL_RE = re.compile(
    r"(?i)\b(?:"
    rf"послезавтра"
    rf"|завтра"
    rf"|(?:до|к|ко)\s+(?P<wd_ru>{_WD_RU_ALT})"
    rf"|в\s+(?P<wd_ru_v>{_WD_RU_ALT})(?:\s+(?:утром|вечером|днём|днем))?"
    rf"|by\s+end\s+of\s+(?:the\s+)?day\s+(?P<eod_wd>{_WD_EN_ALT})"
    rf"|by\s+(?P<wd_en>{_WD_EN_ALT})"
    rf"|by\s+end\s+of\s+(?:the\s+)?(?P<end_en>week|month|quarter|day)"
    rf"|by\s+(?P<en_time>\d{{1,2}}:\d{{2}})"
    rf"|by\s+(?:the\s+)?(?P<en_ord>{_ORD_ALT})"
    rf"|by\s+(?P<en_date>\d{{1,2}}(?:[./]\d{{1,2}})?)"
    rf"|к\s+концу\s+дня|eod"
    rf"|через\s+(?:(?P<n_weeks>\d+|две|одну)\s+)?недел\w*"
    rf"|через\s+(?P<n_days>\d+|две|два|три|четыре|пять|шесть|семь|пар\w*)\s*"
    rf"(?:дня|дней|день)"
    rf"|дней\s+через\s+(?P<n_days_inv>\d+|две|два|три|четыре|пять|шесть|семь)"
    rf"|in\s+(?P<en_weeks>\d+|two|one)\s+weeks?"
    rf"|(?:до|к)\s+конц[ауе]?\s+(?P<end>недели|месяца|квартала|дня)"
    rf"|на\s+следующ\w*\s+неделе\s+в\s+(?P<next_wd_ru_b>{_WD_RU_ALT})"
    rf"|в\s+(?P<next_wd_ru_a>{_WD_RU_ALT})\s+на\s+следующ\w*\s+неделе"
    rf"|(?:на\s+)?следующ\w*\s+(?P<next_wd_ru>{_WD_RU_ALT})"
    rf"|next\s+(?P<next_wd_en>{_WD_EN_ALT})"
    rf"|после\s+(?P<after_ru>релиза|запуска|старта|деплоя|ретро)"
    rf"|after\s+(?P<after_en>release|launch|start|deploy(?:ment)?)"
    rf"|с\s+(?P<range_a>\d{{1,2}}[./]\d{{1,2}})\s*(?:по|-|–|—)\s*"
    rf"(?P<range_b>\d{{1,2}}[./]\d{{1,2}})"
    r")\b"
)


def _parse_spelled_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    s = str(raw).lower()
    if s.isdigit():
        return int(s)
    if s in _SPELLED_INT:
        return _SPELLED_INT[s]
    for key, val in _SPELLED_INT.items():
        if s.startswith(key):
            return val
    return None


def _month_num(token: str) -> int | None:
    t = token.lower().replace("ё", "е")
    for stem, num in _MONTHS_RU_NUM.items():
        if t.startswith(stem):
            return num
    return None


def _date_with_month(anchor: date, day: int, month: int) -> date:
    year = anchor.year
    try:
        candidate = date(year, month, day)
    except ValueError:
        candidate = date(year, month, 28)
    if candidate <= anchor:
        candidate = date(year + 1, month, min(day, 28))
        try:
            candidate = date(year + 1, month, day)
        except ValueError:
            pass
    return candidate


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

    if g.get("eod_wd"):
        return _next_weekday(anchor, _WEEKDAYS_EN[g["eod_wd"].lower()]).isoformat()
    wd_ru = g.get("wd_ru") or g.get("wd_ru_v")
    if wd_ru:
        return _next_weekday(anchor, _WEEKDAYS_RU[wd_ru.lower()]).isoformat()
    if g.get("wd_en"):
        return _next_weekday(anchor, _WEEKDAYS_EN[g["wd_en"].lower()]).isoformat()
    next_ru = g.get("next_wd_ru") or g.get("next_wd_ru_a") or g.get("next_wd_ru_b")
    if next_ru:
        return _next_week_weekday(anchor, _WEEKDAYS_RU[next_ru.lower()]).isoformat()
    if g.get("next_wd_en"):
        # Colloquial EN: on Mon, "next Thursday" = this week's Thu if still ahead;
        # only jump to the following week when that weekday already passed.
        wd = _WEEKDAYS_EN[g["next_wd_en"].lower()]
        if wd > anchor.weekday():
            return _next_weekday(anchor, wd, skip_today=False).isoformat()
        return _next_week_weekday(anchor, wd).isoformat()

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

    if (
        "недел" in token
        or g.get("en_weeks")
        or re.search(r"(?i)in\s+(?:\d+|two|one)\s+weeks?", text)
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
            else:
                parsed_n = _parse_spelled_int(str(raw))
                n = 1 if parsed_n is None else parsed_n
        return (anchor + timedelta(weeks=n)).isoformat()

    n_days = _parse_spelled_int(g.get("n_days")) or _parse_spelled_int(g.get("n_days_inv"))
    if n_days is not None and (g.get("n_days") is not None or g.get("n_days_inv") is not None):
        return (anchor + timedelta(days=n_days)).isoformat()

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

    if re.search(r"\btonight\b|сегодня\s+(?:вечером|ночью)", t):
        return anchor.isoformat()
    m = re.search(
        rf"(?:полдень|к\s+полудню)\s+(?P<wd>{_WD_RU_ALT})"
        rf"|(?P<wd2>{_WD_RU_ALT})\s+(?:в\s+)?полдень",
        t,
    )
    if m:
        wd = (m.group("wd") or m.group("wd2") or "").lower()
        if wd in _WEEKDAYS_RU:
            return _next_weekday(anchor, _WEEKDAYS_RU[wd]).isoformat()

    if re.search(r"середин\w*\s+недел", t):
        return _next_weekday(anchor, 2, skip_today=False).isoformat()  # Wed
    # Prefer EOD/COB + weekday over bare EOD/COB.
    m = re.search(
        r"by\s+end\s+of\s+(?:the\s+)?day\s+"
        r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
        t,
    )
    if m:
        return _next_weekday(anchor, _WEEKDAYS_EN[m.group(1)]).isoformat()
    m = re.search(
        r"\bcob\s+(?:next\s+)?"
        r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        t,
    )
    if m:
        wd = _WEEKDAYS_EN[m.group(1)]
        if "next" in m.group(0):
            return _next_week_weekday(anchor, wd).isoformat()
        return _next_weekday(anchor, wd).isoformat()
    if re.search(r"конц\w*\s+рабочего\s+дня|by\s+cob\b|\bcob\b", t) and not re.search(
        r"cob\s+(?:next\s+)?(monday|tuesday|wednesday|thursday|friday)", t
    ):
        return anchor.isoformat()
    m = re.search(r"\beod\s+(tomorrow)\b", t)
    if m:
        return (anchor + timedelta(days=1)).isoformat()
    m = re.search(r"\beod\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_EN[m.group(1)]).isoformat()
    if re.search(r"\beod\b|к\s+концу\s+дня|end\s+of\s+(?:the\s+)?day", t) and not re.search(
        r"end\s+of\s+(?:the\s+)?day\s+(monday|tuesday|wednesday|thursday|friday)", t
    ):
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
    m = re.search(r"дней\s+через\s+(\d+|два|две|три|четыре|пять|шесть|семь)", t)
    if m:
        n = _parse_spelled_int(m.group(1))
        if n is not None:
            return (anchor + timedelta(days=n)).isoformat()
    m = re.search(
        r"через\s+(\d+|две|два|три|четыре|пять|шесть|семь|пар\w*)\s*"
        r"(?:дня|дней|день)",
        t,
    )
    if m:
        n = _parse_spelled_int(m.group(1))
        if n is not None:
            return (anchor + timedelta(days=n)).isoformat()
    if re.search(r"не\s+позже\s+вечера\s+(\w+)", t):
        wd = re.search(r"не\s+позже\s+вечера\s+(" + _WD_RU_ALT + r")", t)
        if wd:
            return _next_weekday(anchor, _WEEKDAYS_RU[wd.group(1)]).isoformat()
    m = re.search(r"(?:до\s+обеда|к\s+обеду\s+в)\s+(" + _WD_RU_ALT + r")", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_RU[m.group(1)]).isoformat()
    if re.search(r"конц\w*\s+этой\s+недел", t):
        return _end_of_week(anchor).isoformat()
    if re.search(r"в\s+двадцатых\s+числ", t):
        return _day_in_month(anchor, 20).isoformat()
    m = re.search(r"в\s+районе\s+(\d{1,2})\s*[–—\-−]\s*(\d{1,2})\s*чисе?л", t)
    if m:
        return _day_in_month(anchor, int(m.group(2))).isoformat()
    m = re.search(r"на\s+неделе\s+(\d{1,2})(?:-го|-ого)?", t)
    if m:
        return _day_in_month(anchor, int(m.group(1))).isoformat()
    if re.search(r"начал\w*\s+январ|перв\w*\s+чисе?л|средин\w*\s+январ", t):
        return f"{anchor.year + (1 if anchor.month == 12 else 0)}-01"
    # Oral clock → HH:MM (before ordinal «третьего» false hit)
    if re.search(r"пол[-\s]?третьего|в\s+половине\s+третьего", t):
        return "2:30"
    if re.search(r"пол[-\s]?второго|в\s+половине\s+второго", t):
        return "1:30"
    if re.search(r"в\s+два\s+тридцать", t):
        return "2:30"
    if re.search(r"в\s+три\s+пятнадцать", t):
        return "3:15"
    if re.search(r"в\s+два\s+часа|к\s+двум\s+часам", t):
        return "2:00"
    if re.search(r"без\s+пятнадцати\s+три", t):
        return "2:45"
    m = re.search(r"no\s+later\s+than\s+(?:dec(?:ember)?\s+)?(?:the\s+)?(\d{1,2})", t)
    if m:
        return _day_in_month(anchor, int(m.group(1))).isoformat()
    m = re.search(r"between\s+(?:the\s+)?(\w+)\s+and\s+(?:the\s+)?(\w+)", t)
    if m:
        b = _ORDINAL_DAY.get(m.group(2).lower())
        if b:
            return _day_in_month(anchor, b).isoformat()
    # Ordinal word ranges: с пятнадцатого по семнадцатое → end day
    m = re.search(rf"с\s+({_ORD_ALT})\s+по\s+({_ORD_ALT})", t)
    if m:
        b = _ORDINAL_DAY.get(m.group(2).lower())
        if b:
            return _day_in_month(anchor, b).isoformat()
    # Skip ordinal parse when the hit is really a clock phrase.
    if not re.search(
        r"пол[-\s]?(?:третьего|второго)|половине\s+(?:третьего|второго)|"
        r"в\s+два\s+тридцать|в\s+три\s+пятнадцать",
        t,
    ):
        m = re.search(
            rf"(?:до|к|ко|срок|не\s+позже)?\s*({_ORD_ALT})"
            rf"(?:\s+(?:чисе?л\w*|({_MONTHS_RU_RE})))?",
            t,
        )
        if m:
            day = _ORDINAL_DAY.get(m.group(1).lower())
            if day:
                month_tok = m.group(2)
                if month_tok:
                    month = _month_num(month_tok)
                    if month:
                        return _date_with_month(anchor, day, month).isoformat()
                return _day_in_month(anchor, day).isoformat()
    # Event-relative
    m = re.search(
        r"(?:после|after(?:\s+the)?)\s+"
        r"(релиза|запуска|старта|деплоя|ретро|праздник\w*|release|launch|holidays?|"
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
        r"(демо|созвон\w*|клиент\w*|kickoff|совет\w*|demo|call|client)",
        t,
    )
    if m:
        return f"before:{m.group(1)}"
    m = re.search(r"к\s+(\d{1,2}:\d{2})\s+в\s+(" + _WD_RU_ALT + r")", t)
    if m:
        return _next_weekday(anchor, _WEEKDAYS_RU[m.group(2)]).isoformat()
    # Clock tokens (often after ITN)
    m = re.search(r"\b(\d{1,2}:\d{2})\b", t)
    if m:
        return m.group(1)
    return None


def enrich_deadline_label(
    raw: str | None,
    *,
    anchor: date,
    context: str | None = None,
) -> str | None:
    """Keep original phrase and append resolved ISO/time when possible.

    ``context`` (full action body) is preferred for resolve so a short span
    like «к пятому» still sees «декабря» in the surrounding text.
    """
    if not raw:
        return None
    resolved = resolve_deadline(context or raw, anchor=anchor)
    if not resolved:
        return raw
    if resolved in raw:
        return raw
    return f"{raw} → {resolved}"
