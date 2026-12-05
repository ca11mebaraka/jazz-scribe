"""glossary explain diagnostic."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.glossary_explain import explain_polish, format_explain_text

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "glossaries" / "manifest.toml"


def test_explain_reports_exact_hit() -> None:
    final, hits = explain_polish(
        "поднимем эс-эл-эй и ку-эй",
        glossary_path=MANIFEST,
        numbers=False,
    )
    assert "SLA" in final or "QA" in final
    assert hits
    assert any(h.stage == "exact" or h.stage == "whole_word" for h in hits)
    body = format_explain_text("поднимем эс-эл-эй и ку-эй", final, hits)
    assert "hits:" in body


def test_explain_numbers() -> None:
    final, hits = explain_polish(
        "релиз ноль один двадцать два",
        glossary_path=None,
        numbers=True,
    )
    assert "0.1.22" in final
    assert any(h.stage == "numbers" for h in hits)


def test_explain_no_hit() -> None:
    final, hits = explain_polish("простая фраза без терминов", glossary_path=None)
    assert final == "простая фраза без терминов"
    assert hits == []
