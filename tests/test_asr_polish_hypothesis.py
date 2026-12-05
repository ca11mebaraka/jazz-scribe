"""Property-based tests for RU number polish (hypothesis)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    PolishOptions,
    apply_term_glossary,
    normalize_ru_numbers,
    polish_asr_text,
)

# Known phrase → digit pairs from polish._NUMBER_PHRASES
_KNOWN = (
    ("девятьсот восемьдесят семь", "987"),
    ("две тысячи двадцать шесть", "2026"),
    ("две тысячи двадцать шестого", "2026"),
    ("ноль один девять", "0.1.9"),
    ("двадцать второго", "22"),
    ("двадцать второе", "22"),
    ("тридцать первого", "31"),
    ("тридцать первое", "31"),
    ("пятнадцатое", "15"),
    ("пятнадцатого", "15"),
    ("сорок два", "42"),
    ("сорок две", "42"),
)


@given(st.sampled_from(_KNOWN))
@settings(max_examples=50)
def test_normalize_known_phrases_property(pair: tuple[str, str]) -> None:
    src, dst = pair
    out = normalize_ru_numbers(f"префикс {src} суффикс")
    assert dst in out
    assert src not in out.casefold() or dst in src  # replaced or phrase equals digit


@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=200))
@settings(max_examples=80, deadline=None)
def test_normalize_never_raises_and_returns_str(text: str) -> None:
    out = normalize_ru_numbers(text)
    assert isinstance(out, str)


@given(st.one_of(st.none(), st.just(""), st.just("   "), st.just("\n\t")))
@settings(max_examples=20)
def test_polish_emptyish_inputs(text: str | None) -> None:
    # polish_asr_text accepts str; guard None via `or ""` pattern used by callers
    raw = text or ""
    out = polish_asr_text(raw, options=PolishOptions())
    assert out == raw


@given(
    st.lists(st.sampled_from(_KNOWN), min_size=1, max_size=5, unique_by=lambda p: p[0]),
)
@settings(max_examples=40, deadline=None)
def test_normalize_longest_first_multiple(phrases: list[tuple[str, str]]) -> None:
    blob = " и ".join(src for src, _ in phrases)
    out = normalize_ru_numbers(blob)
    for _src, dst in phrases:
        assert dst in out


@given(st.text(min_size=0, max_size=80))
@settings(max_examples=40, deadline=None)
def test_glossary_idempotent_on_canonical(text: str) -> None:
    """Applying glossary twice should not keep mutating (when map values are stable)."""
    once = apply_term_glossary(text, DEFAULT_TERM_GLOSSARY)
    twice = apply_term_glossary(once, DEFAULT_TERM_GLOSSARY)
    assert once == twice


def test_normalize_none_like_empty() -> None:
    assert normalize_ru_numbers("") == ""
