"""Multi-speaker attribution scoring (#78)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.offline import refs_from_corpus, speaker_map_from_corpus
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_multi_speaker_perfect_attribution() -> None:
    corpus = load_corpus("multi_speaker_ru", fixtures_dir=FIX)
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
    assert result.wer == 0.0


def test_multi_speaker_confusion_detected() -> None:
    corpus = load_corpus("multi_speaker_ru", fixtures_dir=FIX)
    smap = speaker_map_from_corpus(corpus)
    # Swap names on all hyps → confusion.
    wrong = {
        "speaker_a": smap["speaker_b"],
        "speaker_b": smap["speaker_a"],
    }
    hyps = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name=wrong[u.speaker],
        )
        for u in corpus.utterances
    ]
    result = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert result.attribution_accuracy == 0.0
    assert result.speaker_confusion_count == len(corpus.utterances)
