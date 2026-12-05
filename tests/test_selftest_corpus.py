"""Corpus loader for selftest fixtures (#74)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.selftest.corpus import Corpus, default_fixtures_dir, load_corpus

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_default_fixtures_dir_points_at_repo_fixtures() -> None:
    assert default_fixtures_dir() == FIX
    assert (default_fixtures_dir() / "smoke_ru.json").is_file()


def test_load_smoke_ru_corpus() -> None:
    corpus = load_corpus("smoke_ru", fixtures_dir=FIX)
    assert isinstance(corpus, Corpus)
    assert corpus.id == "smoke_ru"
    assert corpus.language == "ru"
    assert len(corpus.utterances) >= 3
    assert corpus.utterances[0].text
    assert corpus.utterances[0].speaker == "speaker_a"
    assert "Спикер" in corpus.speakers["speaker_a"].display_name


def test_load_meeting_and_multi_speaker() -> None:
    meeting = load_corpus("meeting_ru", fixtures_dir=FIX)
    multi = load_corpus("multi_speaker_ru", fixtures_dir=FIX)
    assert len(meeting.utterances) >= 5
    assert set(multi.speakers) == {"speaker_a", "speaker_b"}
    speakers_used = {u.speaker for u in multi.utterances}
    assert speakers_used == {"speaker_a", "speaker_b"}


def test_load_unknown_corpus_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_corpus("no_such_corpus", fixtures_dir=FIX)


def test_corpus_has_no_real_pdn_markers() -> None:
    """Sanity: fixtures stay synthetic (no phone/email patterns)."""
    for name in ("smoke_ru", "meeting_ru", "multi_speaker_ru"):
        text = " ".join(u.text for u in load_corpus(name, fixtures_dir=FIX).utterances)
        assert "@" not in text
        assert "+7" not in text
