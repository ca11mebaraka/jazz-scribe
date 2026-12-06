"""New selftest corpora: noise, interruptions, three speakers, fast speech."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.corpus import list_corpus_ids, load_corpus
from jazz_scribe.selftest.offline import refs_from_corpus, speaker_map_from_corpus
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_new_corpora_listed() -> None:
    ids = set(list_corpus_ids(fixtures_dir=FIX))
    for need in ("noise_ru", "interruptions_ru", "three_speakers_ru", "fast_speech_ru"):
        assert need in ids


def test_three_speakers_attribution() -> None:
    corpus = load_corpus("three_speakers_ru", fixtures_dir=FIX)
    assert len(corpus.speakers) == 3
    smap = speaker_map_from_corpus(corpus)
    hyps = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name=smap[u.speaker],
        )
        for u in corpus.utterances
    ]
    result = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert result.attribution_accuracy == 1.0
    assert result.speaker_confusion_count == 0


def test_interruptions_corpus_has_overlap_tags() -> None:
    corpus = load_corpus("interruptions_ru", fixtures_dir=FIX)
    tags = {t for u in corpus.utterances for t in u.tags}
    assert "interrupt" in tags
    assert len(corpus.speakers) == 2


def test_interruptions_two_speakers_score_with_overlap_tags() -> None:
    """Simultaneous/interrupt turns: both speakers attributed when hyps match refs.

    Product path is per-participant PCM (no mixed diarization); corpus locks
    the offline scoring contract for rapid turn-taking.
    """
    corpus = load_corpus("interruptions_ru", fixtures_dir=FIX)
    smap = speaker_map_from_corpus(corpus)
    overlap_n = sum(1 for u in corpus.utterances if "overlap" in u.tags)
    assert overlap_n >= 2
    hyps = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name=smap[u.speaker],
        )
        for u in corpus.utterances
    ]
    result = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert result.attribution_accuracy == 1.0
    assert result.speaker_confusion_count == 0
    assert result.wer == 0.0


def test_noise_and_fast_speech_load() -> None:
    noise = load_corpus("noise_ru", fixtures_dir=FIX)
    fast = load_corpus("fast_speech_ru", fixtures_dir=FIX)
    assert "noise" in noise.tags or any("noise" in u.tags for u in noise.utterances)
    assert fast.utterances
    assert noise.max_wer is not None
