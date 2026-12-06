"""Offline WER/CER scorer and utterance alignment (#75)."""

from __future__ import annotations

from jazz_scribe.selftest.scorer import (
    HypothesisUtterance,
    ReferenceUtterance,
    cer,
    score_transcript,
    wer,
)


def test_wer_exact_match_zero() -> None:
    assert wer("привет мир", "привет мир") == 0.0


def test_wer_one_substitution() -> None:
    assert wer("привет мир", "привет всем") == 0.5


def test_cer_insertion() -> None:
    assert cer("абв", "абвг") == 1.0 / 3.0


def test_score_perfect_alignment() -> None:
    refs = [
        ReferenceUtterance(id="s1", speaker="speaker_a", text="Добрый день"),
        ReferenceUtterance(id="s2", speaker="speaker_a", text="Начинаем встречу"),
    ]
    hyps = [
        HypothesisUtterance(
            text="добрый день",
            participant_id="p1",
            participant_name="Спикер (самотест)",
        ),
        HypothesisUtterance(
            text="начинаем встречу",
            participant_id="p1",
            participant_name="Спикер (самотест)",
        ),
    ]
    result = score_transcript(
        refs,
        hyps,
        speaker_map={"speaker_a": "Спикер (самотест)"},
    )
    assert result.wer == 0.0
    assert result.cer == 0.0
    assert result.attribution_accuracy == 1.0
    assert len(result.utterances) == 2
    assert all(u.aligned for u in result.utterances)


def test_score_handles_asr_skip_and_extra() -> None:
    refs = [
        ReferenceUtterance(id="s1", speaker="a", text="один"),
        ReferenceUtterance(id="s2", speaker="a", text="два"),
        ReferenceUtterance(id="s3", speaker="a", text="три"),
    ]
    hyps = [
        HypothesisUtterance(text="один", participant_id="p", participant_name="A"),
        # missing «два»
        HypothesisUtterance(text="три", participant_id="p", participant_name="A"),
        HypothesisUtterance(text="лишнее", participant_id="p", participant_name="A"),
    ]
    # Unequal lengths → greedy live alignment (not positional).
    result = score_transcript(refs, hyps, speaker_map={"a": "A"}, positional=False)
    assert result.utterances[0].wer == 0.0
    assert result.utterances[1].aligned is False or result.utterances[1].wer == 1.0
    assert result.wer > 0.0


def test_positional_keeps_high_wer_hyp_not_false_empty() -> None:
    """SOVA-like paraphrase must not become empty_hyp via 0.75 align drop."""
    refs = [
        ReferenceUtterance(
            id="sova_test_00454",
            speaker="speaker_a",
            text="если не знаю как они оценивают проекты",
        ),
        ReferenceUtterance(
            id="sova_test_01149",
            speaker="speaker_a",
            text="с эчпочмаками ха-ха",
        ),
    ]
    hyps = [
        HypothesisUtterance(
            text="то есть я не знаю как они оценивали мой проект и",
            participant_name="Диктор (SOVA)",
        ),
        HypothesisUtterance(
            text="с эшпы шмаками хи хи",
            participant_name="Диктор (SOVA)",
        ),
    ]
    result = score_transcript(
        refs,
        hyps,
        speaker_map={"speaker_a": "Диктор (SOVA)"},
    )
    assert all(u.aligned for u in result.utterances)
    assert all(u.hyp_text.strip() for u in result.utterances)
    assert result.utterances[0].wer >= 0.75
    assert result.attribution_accuracy == 1.0


def test_micro_wer_sums_edits_not_concat() -> None:
    """Aggregate WER must not let cross-utterance alignment cancel errors."""
    refs = [
        ReferenceUtterance(id="a", speaker="s", text="один два"),
        ReferenceUtterance(id="b", speaker="s", text="три четыре"),
    ]
    hyps = [
        HypothesisUtterance(text="один два", participant_name="S"),
        HypothesisUtterance(text="пять шесть", participant_name="S"),
    ]
    result = score_transcript(refs, hyps, speaker_map={"s": "S"})
    # Second utt is 2/2 wrong → micro = 2 edits / 4 ref tokens = 0.5
    assert result.wer == 0.5
    assert result.utterances[0].wer == 0.0
    assert result.utterances[1].wer == 1.0


def test_attribution_penalty_on_wrong_speaker() -> None:
    refs = [ReferenceUtterance(id="s1", speaker="a", text="привет")]
    hyps = [
        HypothesisUtterance(
            text="привет",
            participant_id="p2",
            participant_name="Wrong Name",
        )
    ]
    result = score_transcript(refs, hyps, speaker_map={"a": "Expected Name"})
    assert result.attribution_accuracy == 0.0
    assert result.speaker_confusion_count == 1
