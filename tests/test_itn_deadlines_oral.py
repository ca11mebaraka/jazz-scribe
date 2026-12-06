"""Oral number/date/time ITN + deadline resolve regressions."""

from __future__ import annotations

from datetime import date

from jazz_scribe.asr.polish import normalize_ru_numbers
from jazz_scribe.llm.deadlines import (
    enrich_deadline_label,
    find_deadline_span,
    resolve_deadline,
)

ANCHOR = date(2026, 12, 6)


def test_normalize_ru_numbers_ordinals_and_clock() -> None:
    assert normalize_ru_numbers("к двадцать пятому") == "к 25"
    assert normalize_ru_numbers("двадцать второго") == "22"
    assert "5" in normalize_ru_numbers("пятого декабря")
    assert normalize_ru_numbers("в два тридцать") == "2:30"
    assert normalize_ru_numbers("пол-третьего") == "2:30"
    assert normalize_ru_numbers("пол третьего") == "2:30"
    assert normalize_ru_numbers("в половине третьего") == "2:30"
    assert normalize_ru_numbers("без пятнадцати три") == "2:45"
    # Existing magnitude phrases stay.
    assert "11000" in normalize_ru_numbers("около одиннадцать тысяч рублей")


def test_deadline_midweek_diminutive_and_weekday_morning() -> None:
    assert resolve_deadline("к серединке недели", anchor=ANCHOR) == "2026-12-09"
    span = find_deadline_span("к серединке недели")
    assert span and "середин" in span
    assert "2026-12-09" in (enrich_deadline_label(span, anchor=ANCHOR) or "")

    assert resolve_deadline("в четверг утром", anchor=ANCHOR) == "2026-12-10"
    assert find_deadline_span("в четверг утром")


def test_deadline_spelled_day_offsets_and_inverted() -> None:
    assert resolve_deadline("через три дня", anchor=ANCHOR) == "2026-12-09"
    assert resolve_deadline("дней через пять", anchor=ANCHOR) == "2026-12-11"
    assert resolve_deadline("через пару дней", anchor=ANCHOR) == "2026-12-08"


def test_deadline_compound_ordinals_and_month() -> None:
    assert resolve_deadline("к двадцать пятому", anchor=ANCHOR) == "2026-12-25"
    assert resolve_deadline("двадцать второго", anchor=ANCHOR) == "2026-12-22"
    assert resolve_deadline("до тридцать первого", anchor=ANCHOR) == "2026-12-31"
    assert resolve_deadline("пятнадцатое декабря", anchor=ANCHOR) == "2026-12-15"
    # Day already passed this December → next year.
    assert resolve_deadline("пятого декабря", anchor=ANCHOR) == "2027-12-05"
    span = find_deadline_span("пятого декабря")
    assert span and "декабр" in span
    assert "2027-12-05" in (
        enrich_deadline_label(span, anchor=ANCHOR, context="пятого декабря") or ""
    )


def test_deadline_ordinal_range_and_twenties_window() -> None:
    assert resolve_deadline("с пятнадцатого по семнадцатое", anchor=ANCHOR) == "2026-12-17"
    assert resolve_deadline("в районе 22–24 чисел", anchor=ANCHOR) == "2026-12-24"
    assert resolve_deadline("на неделе 20-го", anchor=ANCHOR) == "2026-12-20"


def test_deadline_clock_phrases_not_ordinal_false_hit() -> None:
    assert resolve_deadline("пол-третьего", anchor=ANCHOR) == "2:30"
    assert resolve_deadline("в два тридцать", anchor=ANCHOR) == "2:30"
    span = find_deadline_span("пол-третьего")
    assert span and "пол" in span
    assert "2:30" in (enrich_deadline_label(span, anchor=ANCHOR) or "")


def test_deadline_eod_weekday_and_lunch_friday() -> None:
    assert resolve_deadline("by end of day Tuesday", anchor=ANCHOR) == "2026-12-08"
    assert resolve_deadline("к обеду в пятницу", anchor=ANCHOR) == "2026-12-11"
