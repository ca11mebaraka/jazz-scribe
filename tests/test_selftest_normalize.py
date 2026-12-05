"""Text normalization for selftest scoring (#75)."""

from __future__ import annotations

from jazz_scribe.selftest.normalize import normalize_text


def test_normalize_lower_nfc_strip_punct() -> None:
    assert normalize_text("  Привет, Мир! ") == "привет мир"


def test_normalize_yo_to_ye() -> None:
    assert normalize_text("ёлка Ёжик", yo_to_ye=True) == "елка ежик"
    assert normalize_text("ёлка", yo_to_ye=False) == "ёлка"


def test_normalize_collapses_whitespace() -> None:
    assert normalize_text("а   б\tв\nг") == "а б в г"


def test_normalize_keeps_digits_and_names() -> None:
    out = normalize_text("Иван Петров, срок 15 декабря, jazz-scribe v0.1.9")
    assert "иван" in out
    assert "петров" in out
    assert "15" in out
    assert "jazz-scribe" in out or "jazzscribe" in out
