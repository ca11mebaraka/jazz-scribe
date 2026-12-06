"""Expanded meeting_ru golden tags: numbers/dates/names/anglicisms/interruptions/shorts."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.corpus import load_corpus

FIX = Path(__file__).resolve().parents[1] / "src" / "jazz_scribe" / "selftest" / "fixtures"


def test_meeting_ru_covers_night_quality_tags() -> None:
    corpus = load_corpus("meeting_ru", fixtures_dir=FIX)
    assert len(corpus.utterances) >= 14
    assert set(corpus.speakers) == {"speaker_a", "speaker_b"}
    tags = {t for u in corpus.utterances for t in u.tags}
    for needed in ("numbers", "dates", "names", "anglicisms", "interruptions", "short"):
        assert needed in tags, f"missing tag {needed} in {sorted(tags)}"
    # Interrupt: incomplete line then override by other speaker.
    by_id = {u.id: u for u in corpus.utterances}
    assert by_id["m11"].text.rstrip().endswith("—") or by_id["m11"].text.rstrip().endswith("-")
    assert by_id["m12"].speaker == "speaker_b"
    assert by_id["m13"].text.strip().lower() in {"ок", "ок.", "ok", "ok."}
    assert len(by_id["m14"].text.split()) <= 3
