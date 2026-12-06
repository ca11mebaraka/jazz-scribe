"""Edge cases for ASR post-process: empty/silent PCM, hallucinations, turbo."""

from __future__ import annotations

import struct

from jazz_scribe.asr.postprocess import boost_quiet_pcm16, clean_asr_text, pcm_rms


def _pcm(samples: list[int]) -> bytes:
    return b"".join(struct.pack("<h", s) for s in samples)


def test_pcm_rms_empty_and_odd_byte() -> None:
    assert pcm_rms(b"") == 0.0
    assert pcm_rms(b"\x00") == 0.0  # odd length truncated → empty samples
    assert pcm_rms(_pcm([0, 0, 0, 0])) == 0.0
    loud = pcm_rms(_pcm([20000, -20000] * 100))
    assert loud > 0.5


def test_boost_quiet_pcm16_scales_near_silent_only() -> None:
    quiet = _pcm([100, -100] * 800)  # RMS ~0.003
    assert pcm_rms(quiet) < 0.01
    boosted = boost_quiet_pcm16(quiet)
    assert pcm_rms(boosted) > pcm_rms(quiet)
    assert pcm_rms(boosted) <= 0.05  # capped toward target
    loud = _pcm([8000, -8000] * 800)
    assert boost_quiet_pcm16(loud) == loud  # unchanged above threshold
    assert boost_quiet_pcm16(b"") == b""


def test_boost_quiet_recovers_distant_mic_mid_quiet() -> None:
    """Distant / far-mic RMS ~0.012–0.019 must get soft preamp (thr 0.02).

    Measured 2026-12-07: thr 0.01→0.02; distant gain=0.15 n=20 mean WER
    −0.36 pp; clean sealed subset of newly boosted clips ΔWER=0.
    """
    # ~0.015 RMS square wave (between old 0.01 and new 0.02 thresholds).
    mid = _pcm([500, -500] * 1600)
    rms = pcm_rms(mid)
    assert 0.01 < rms < 0.02
    boosted = boost_quiet_pcm16(mid)
    assert boosted != mid
    assert pcm_rms(boosted) > rms


def test_clean_empty_and_whitespace() -> None:
    assert clean_asr_text("", profile="balanced", segment_duration_s=1.0) == ""
    assert clean_asr_text("   ", profile="balanced", segment_duration_s=1.0) == ""


def test_clean_keeps_short_backchannels() -> None:
    for word in ("угу", "ага", "да", "нет", "ок", "хорошо"):
        assert clean_asr_text(word, profile="fast", segment_duration_s=0.3) == word


def test_clean_keeps_interjections_under_no_speech_gate() -> None:
    """Meeting fillers «хм»/«эм» must not be wiped by high no_speech_prob."""
    for word in ("хм", "эм", "ээ", "мм"):
        assert (
            clean_asr_text(
                word,
                profile="balanced",
                segment_duration_s=0.3,
                no_speech_prob=0.9,
            )
            == word
        )


def test_clean_drops_blocklisted_hallucinations() -> None:
    assert clean_asr_text("продолжение следует", profile="balanced", segment_duration_s=2.0) == ""
    assert clean_asr_text("Thanks for watching", profile="balanced", segment_duration_s=2.0) == ""
    assert clean_asr_text("[музыка]", profile="balanced", segment_duration_s=1.0) == ""
    assert clean_asr_text("like and subscribe", profile="balanced", segment_duration_s=2.0) == ""
    assert (
        clean_asr_text("Please like and subscribe!", profile="balanced", segment_duration_s=2.0)
        == ""
    )
    assert clean_asr_text("Music", profile="balanced", segment_duration_s=1.0) == ""
    assert clean_asr_text("[Music]", profile="balanced", segment_duration_s=1.0) == ""
    assert clean_asr_text("(Music)", profile="balanced", segment_duration_s=1.0) == ""
    assert clean_asr_text("Music.", profile="balanced", segment_duration_s=1.0) == ""
    # Real speech mentioning music must survive (not near-exact dump).
    keep = "обсудили фоновую music дорожку для демо ролика команды"
    assert (
        clean_asr_text(keep, profile="balanced", segment_duration_s=4.0, pcm_rms_value=0.05)
        == keep
    )


def test_clean_drops_low_energy_long_text() -> None:
    text = "Это явно галлюцинация на тишине из четырёх слов"
    out = clean_asr_text(
        text,
        profile="balanced",
        segment_duration_s=2.0,
        pcm_rms_value=0.001,
    )
    assert out == ""


def test_clean_drops_too_dense_chars_per_second() -> None:
    # 100 chars in 1s → > 60 cps
    text = "а" * 100
    assert clean_asr_text(text, profile="quality", segment_duration_s=1.0) == ""


def test_clean_turbo_repetitive_hallucination() -> None:
    text = "слово " * 20
    assert (
        clean_asr_text(
            text.strip(),
            profile="quality",
            segment_duration_s=3.0,
            model="large-v3-turbo",
        )
        == ""
    )


def test_clean_turbo_short_chunk_dense() -> None:
    words = " ".join(f"токен{i}" for i in range(12))
    assert (
        clean_asr_text(
            words,
            profile="quality",
            segment_duration_s=0.8,
            model="large-v3-turbo",
        )
        == ""
    )


def test_clean_no_speech_prob_gate() -> None:
    assert (
        clean_asr_text(
            "четыре слова здесь точно",
            profile="balanced",
            segment_duration_s=2.0,
            no_speech_prob=0.9,
        )
        == ""
    )


def test_clean_avg_logprob_gate() -> None:
    assert (
        clean_asr_text(
            "один два три четыре пять",
            profile="balanced",
            segment_duration_s=2.0,
            avg_logprob=-1.5,
        )
        == ""
    )


def test_clean_keeps_normal_speech() -> None:
    text = "Давайте обсудим статус поставки модуля протоколов"
    assert (
        clean_asr_text(text, profile="balanced", segment_duration_s=3.0, pcm_rms_value=0.05) == text
    )


def test_very_long_transcript_line_on_long_audio() -> None:
    """Long legitimate transcript on long audio should survive cps gate."""
    text = ("Обсудили пункт повестки. " * 80).strip()
    out = clean_asr_text(
        text,
        profile="balanced",
        segment_duration_s=120.0,
        pcm_rms_value=0.08,
    )
    assert out == text
