"""RU loanword case/plural form generation."""

from __future__ import annotations

from jazz_scribe.asr.glossary_inflect import expand_entry_variants, generate_ru_loan_forms


def test_docker_case_and_plural_forms() -> None:
    forms = generate_ru_loan_forms("докер")
    assert "докере" in forms
    assert "докеры" in forms
    assert "докеров" in forms


def test_expand_adds_inflections_for_cyrillic_stem() -> None:
    variants = expand_entry_variants("Docker", ["докер"])
    low = {v.casefold() for v in variants}
    assert "докер" in low
    assert "докере" in low
    assert "докеры" in low


def test_expand_skips_latin_only_and_short() -> None:
    variants = expand_entry_variants("API", ["api", "ab"])
    assert variants == ("api", "ab") or set(variants) <= {"api", "ab"}
