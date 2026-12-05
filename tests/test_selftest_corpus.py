"""Corpus loader for selftest fixtures (#74)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.selftest.corpus import (
    Corpus,
    corpus_tag_index,
    default_fixtures_dir,
    effective_utterance_thresholds,
    list_corpus_ids,
    load_corpora_up_to_tier,
    load_corpus,
)
from jazz_scribe.selftest.evals_config import load_evals_config

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_default_fixtures_dir_has_smoke_corpus() -> None:
    # Prefer packaged fixtures (portable); checkout tests/fixtures still works via load_corpus.
    root = default_fixtures_dir()
    assert (root / "smoke_ru.json").is_file()


def test_pause_ms_after_zero_is_preserved(tmp_path: Path) -> None:
    path = tmp_path / "z.json"
    path.write_text(
        '{"id":"z","language":"ru","speakers":{"a":{"display_name":"A"}},'
        '"utterances":[{"id":"u1","speaker":"a","text":"привет","pause_ms_after":0}]}',
        encoding="utf-8",
    )
    # load via fixtures_dir pointing at tmp with renamed file
    (tmp_path / "z.json").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    corpus = load_corpus("z", fixtures_dir=tmp_path)
    assert corpus.utterances[0].pause_ms_after == 0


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
    for name in list_corpus_ids(fixtures_dir=FIX):
        text = " ".join(u.text for u in load_corpus(name, fixtures_dir=FIX).utterances)
        assert "@" not in text
        assert "+7" not in text


def test_tier_metadata_on_smoke_and_meeting() -> None:
    smoke = load_corpus("smoke_ru", fixtures_dir=FIX)
    meeting = load_corpus("meeting_ru", fixtures_dir=FIX)
    assert smoke.tier == 0
    assert smoke.golden is True
    assert "clean" in smoke.tags
    assert meeting.tier == 1
    assert meeting.golden is True
    wer, cer = effective_utterance_thresholds(meeting, meeting.utterances[0])
    assert wer <= 0.35
    assert cer <= 0.22
    # utterance override on m6
    m6 = next(u for u in meeting.utterances if u.id == "m6")
    w6, c6 = effective_utterance_thresholds(meeting, m6)
    assert w6 == 0.40
    assert c6 == 0.22


def test_list_and_filter_by_tier() -> None:
    ids = list_corpus_ids(fixtures_dir=FIX)
    assert "smoke_ru" in ids
    assert "hard_terms_ru" in ids
    assert "fast_speech_ru" in ids
    t0 = load_corpora_up_to_tier(0, fixtures_dir=FIX)
    assert {c.id for c in t0} == {"smoke_ru"}
    t2 = load_corpora_up_to_tier(2, fixtures_dir=FIX)
    ids_t2 = {c.id for c in t2}
    assert "smoke_ru" in ids_t2
    assert "meeting_ru" in ids_t2
    assert "hard_terms_ru" in ids_t2
    assert "multi_speaker_ru" not in ids_t2  # tier 4


def test_tag_index_and_evals_config() -> None:
    hard = load_corpus("hard_terms_ru", fixtures_dir=FIX)
    assert hard.tier == 2
    index = corpus_tag_index(hard)
    assert "abbr" in index
    assert index["abbr"]
    cfg = load_evals_config()
    assert cfg.promote_after_n >= 1
    assert cfg.tier(0).max_wer > 0
    assert cfg.tier(2).max_wer >= cfg.tier(1).max_wer
