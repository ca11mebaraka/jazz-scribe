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


def test_decode_quality_profile_has_higher_beam() -> None:
    opts = resolve_decode_options(AsrConfig(engine="faster_whisper", profile="quality"))
    assert opts.beam_size >= 3
    assert opts.no_speech_threshold <= 0.5


def test_decode_balanced_profile_uses_quality_beam() -> None:
    opts = resolve_decode_options(AsrConfig(engine="faster_whisper", profile="balanced"))
    assert opts.beam_size >= 3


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


def test_normal_text_is_kept() -> None:
    text = "Давайте согласуем сроки поставки."
    assert clean_asr_text(text, profile="quality", segment_duration_s=2.0) == text


def test_short_segment_with_very_long_text_is_dropped() -> None:
    text = " ".join(["термин"] * 40)
    assert clean_asr_text(text, profile="fast", segment_duration_s=0.5) == ""
