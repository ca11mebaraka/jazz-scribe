"""Resolve relative RU/EN deadlines against a meeting anchor (Europe/Moscow)."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")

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

_WD_RU_ALT = "|".join(sorted(_WEEKDAYS_RU, key=len, reverse=True))
_WD_EN_ALT = "|".join(sorted(_WEEKDAYS_EN, key=len, reverse=True))

_REL_RE = re.compile(
    r"(?i)\b(?:"
    rf"послезавтра"
    rf"|завтра"
    rf"|(?:до|к)\s+(?P<wd_ru>{_WD_RU_ALT})"
    rf"|by\s+(?P<wd_en>{_WD_EN_ALT})"
    rf"|by\s+end\s+of\s+(?P<end_en>week|month|quarter)"
    rf"|by\s+(?P<en_date>\d{{1,2}}(?:[./]\d{{1,2}})?)"
    rf"|через\s+(?:(?P<n_weeks>\d+|две|одну)\s+)?недел\w*"
    rf"|через\s+(?P<n_days>\d+)\s*(?:дня|дней|день)"
    rf"|in\s+(?P<en_weeks>\d+)\s+weeks?"
    rf"|(?:до|к)\s+конц[ауе]?\s+(?P<end>недели|месяца|квартала|дня)"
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


def _next_weekday(anchor: date, weekday: int) -> date:
    """Next occurrence of weekday; if anchor is that weekday → +7 days."""
    delta = (weekday - anchor.weekday()) % 7
    if delta == 0:
        delta = 7
    return anchor + timedelta(days=delta)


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


def resolve_deadline(
    text: str | None,
    *,
    anchor: date,
) -> str | None:
    """Return ISO date (YYYY-MM-DD) when relative phrase resolves; else None."""
    if not text:
        return None
    m = _REL_RE.search(text)
    if not m:
        return None
    token = m.group(0).lower()
    g = m.groupdict()

    if "послезавтра" in token:
        return (anchor + timedelta(days=2)).isoformat()
    if token.strip() == "завтра" or re.fullmatch(r"завтра", token.strip()):
        return (anchor + timedelta(days=1)).isoformat()

    if g.get("wd_ru"):
        return _next_weekday(anchor, _WEEKDAYS_RU[g["wd_ru"].lower()]).isoformat()
    if g.get("wd_en"):
        return _next_weekday(anchor, _WEEKDAYS_EN[g["wd_en"].lower()]).isoformat()
    if g.get("en_date"):
        # Absolute calendar fragment — keep as normalized day token via enrich only.
        return None

    if "недел" in token or g.get("en_weeks") or re.search(r"(?i)in\s+\d+\s+weeks?", text):
        if g.get("en_weeks"):
            n = int(g["en_weeks"])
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
    if end in {"недели", "week"}:
        return _end_of_week(anchor).isoformat()
    if end in {"месяца", "month"}:
        return _end_of_month(anchor).isoformat()
    if end in {"квартала", "quarter"}:
        return _end_of_quarter(anchor).isoformat()
    if end in {"дня"}:
        return anchor.isoformat()
    return None


def enrich_deadline_label(raw: str | None, *, anchor: date) -> str | None:
    """Keep original phrase and append resolved ISO date when possible."""
    if not raw:
        return None
    resolved = resolve_deadline(raw, anchor=anchor)
    if not resolved:
        return raw
    if resolved in raw:
        return raw
    return f"{raw} → {resolved}"
