from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_decode_options
from jazz_scribe.asr.postprocess import clean_asr_text


def test_decode_defaults_for_fast_profile() -> None:
    opts = resolve_decode_options(AsrConfig(engine="faster_whisper", profile="fast"))
    assert opts.language == "ru"
    assert opts.beam_size == 1
    assert opts.vad_filter is True
    assert opts.condition_on_previous_text is False
    assert "jazz" in opts.initial_prompt.lower()
    assert opts.min_chunk_s <= 0.35


def test_decode_quality_profile_has_higher_beam() -> None:
    opts = resolve_decode_options(AsrConfig(engine="faster_whisper", profile="quality"))
    assert opts.beam_size >= 3
    assert opts.model == "large-v3-turbo"


def test_decode_balanced_profile_uses_medium() -> None:
    opts = resolve_decode_options(AsrConfig(engine="faster_whisper", profile="balanced"))
    assert opts.beam_size >= 3
    assert opts.model == "medium"
    assert opts.temperature == 0.0


def test_decode_beam_and_temperature_overrides() -> None:
    opts = resolve_decode_options(
        AsrConfig(
            engine="faster_whisper",
            profile="balanced",
            beam_size=1,
            temperature=0.2,
        )
    )
    assert opts.beam_size == 1
    assert opts.temperature == 0.2


def test_turbo_decode_tightens_hallucination_thresholds() -> None:
    turbo = resolve_decode_options(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    small = resolve_decode_options(
        AsrConfig(engine="faster_whisper", profile="fast", model="small")
    )
    assert turbo.no_speech_threshold >= small.no_speech_threshold
    assert turbo.compression_ratio_threshold <= small.compression_ratio_threshold
    assert turbo.min_chunk_s > small.min_chunk_s
    assert turbo.min_speech_ms >= 350
    assert turbo.vad_parameters["min_speech_duration_ms"] >= 250


def test_glossary_is_added_to_prompt() -> None:
    cfg = AsrConfig(
        engine="faster_whisper",
        profile="quality",
        glossary=["СалютДжаз", "протоколист"],
    )
    opts = resolve_decode_options(cfg)
    assert "СалютДжаз" in opts.initial_prompt
    assert "протоколист" in opts.initial_prompt


def test_hallucination_phrase_is_dropped() -> None:
    text = "Продолжение следует"
    assert clean_asr_text(text, profile="quality", segment_duration_s=2.0) == ""


def test_extended_blocklist_phrases_dropped() -> None:
    for phrase in (
        "Редактор субтитров А.Иванов",
        "Подписывайтесь на канал",
        "[музыка]",
        "Аплодисменты",
    ):
        assert (
            clean_asr_text(
                phrase,
                profile="balanced",
                segment_duration_s=1.5,
                model="large-v3-turbo",
            )
            == ""
        )


def test_normal_text_is_kept() -> None:
    text = "Давайте согласуем сроки поставки."
    assert clean_asr_text(text, profile="quality", segment_duration_s=2.0) == text


def test_short_segment_with_very_long_text_is_dropped() -> None:
    text = " ".join(["термин"] * 40)
    assert clean_asr_text(text, profile="fast", segment_duration_s=0.5) == ""


def test_turbo_short_segment_rejects_repetitions() -> None:
    text = "да да да да да да да да да да"
    assert (
        clean_asr_text(
            text,
            profile="balanced",
            segment_duration_s=0.8,
            model="large-v3-turbo",
        )
        == ""
    )
    assert (
        clean_asr_text(
            "нужно нужно нужно нужно проверить проверить проверить интеграцию",
            profile="quality",
            segment_duration_s=1.0,
            model="large-v3-turbo",
        )
        == ""
    )
