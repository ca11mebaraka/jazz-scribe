"""Attribution + audio_loss metrics on expanded multi-speaker corpora."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.offline import (
    perfect_hypotheses_from_corpus,
    refs_from_corpus,
    run_offline_eval,
    speaker_map_from_corpus,
)
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_five_speakers_perfect_attribution() -> None:
    corpus = load_corpus("five_speakers_ru", fixtures_dir=FIX)
    assert len(corpus.speakers) == 5
    smap = speaker_map_from_corpus(corpus)
    hyps = perfect_hypotheses_from_corpus(corpus)
    # perfect_hypotheses sets participant_name from speaker map
    result = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert result.attribution_accuracy == 1.0
    assert result.speaker_confusion_count == 0
    assert result.wer == 0.0


def test_five_speakers_confusion_on_swap() -> None:
    corpus = load_corpus("five_speakers_ru", fixtures_dir=FIX)
    smap = speaker_map_from_corpus(corpus)
    names = list(smap.values())
    # Rotate names → systematic confusion.
    rotated = {sid: names[(i + 1) % len(names)] for i, sid in enumerate(smap)}
    hyps = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name=rotated[u.speaker],
        )
        for u in corpus.utterances
    ]
    result = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert result.attribution_accuracy == 0.0
    assert result.speaker_confusion_count == len(corpus.utterances)


def test_interruptions_and_three_speakers_offline_perfect(tmp_path: Path) -> None:
    for cid in ("interruptions_ru", "three_speakers_ru", "five_speakers_ru"):
        report, code = run_offline_eval(
            corpus_id=cid,
            fixtures_dir=FIX,
            asr_profile="balanced",
            asr_engine_name="mock",
            tts_provider_name="silence",
            out_dir=tmp_path / cid,
            use_perfect_hyp=True,
        )
        assert code == 0, report.failed_checks
        assert report.pass_ is True
        assert report.metrics["attribution_accuracy"] == 1.0
        # perfect-hyp path does not measure remote audio loss
        assert report.metrics.get("audio_loss_ratio", 0.0) == 0.0


def test_interruptions_corpus_rapid_pauses() -> None:
    corpus = load_corpus("interruptions_ru", fixtures_dir=FIX)
    pauses = [u.pause_ms_after for u in corpus.utterances]
    assert max(pauses) <= 120
    assert any("interrupt" in u.tags for u in corpus.utterances)
