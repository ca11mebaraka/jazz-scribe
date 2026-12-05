"""Spoken abbreviations + IT number polish fixtures."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.glossary_packs import load_glossary_path
from jazz_scribe.asr.polish import (
    PolishOptions,
    load_term_glossary,
    normalize_ru_numbers,
    polish_asr_text,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "glossaries" / "manifest.toml"
ABBR = ROOT / "config" / "glossaries" / "builtin" / "95-abbr-spelled.toml"


def test_hyphenated_spoken_abbr() -> None:
    term_map = load_term_glossary(ABBR)
    pack = load_glossary_path(ABBR)
    cases = [
        ("согласовали эс-эл-эй", "SLA"),
        ("прогоним ку-эй", "QA"),
        ("пайплайн си-ай-си-ди", "CI/CD"),
    ]
    for raw, expect in cases:
        out = polish_asr_text(
            raw,
            options=PolishOptions(
                glossary=True,
                numbers=False,
                term_map=term_map,
                glossary_pack=pack,
            ),
        )
        assert expect in out, (raw, out)


def test_it_version_and_ram_numbers() -> None:
    assert "0.1.22" in normalize_ru_numbers("версия ноль один двадцать два")
    assert "512" in normalize_ru_numbers("лимит пятьсот двенадцать мегабайт")
    assert "2026" in normalize_ru_numbers("план на две тысячи двадцать шесть")


def test_abbr_pack_safe_on_neutral_fragment() -> None:
    term_map = load_term_glossary(MANIFEST)
    pack = load_glossary_path(MANIFEST)
    # Common RU words that must not become acronyms.
    raw = "если сидеть тихо и ждать ответа команды"
    out = polish_asr_text(
        raw,
        options=PolishOptions(
            glossary=True,
            numbers=False,
            term_map=term_map,
            glossary_pack=pack,
            fuzzy=False,
        ),
    )
    assert out == raw
