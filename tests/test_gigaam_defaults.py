"""GigaAM profile ids, RU-first auto routing, longform threshold helper."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.asr.factory import _is_ru_language, build_asr_engine
from jazz_scribe.asr.gigaam_engine import _LONGFORM_SAMPLES, stitch_chunk_texts


def test_gigaam_profile_model_ids() -> None:
    assert resolve_model(AsrConfig(engine="gigaam", profile="fast")) == "v2_ctc"
    assert resolve_model(AsrConfig(engine="gigaam", profile="balanced")) == "v2_rnnt"
    assert resolve_model(AsrConfig(engine="gigaam", profile="quality")) == "v2_rnnt"


def test_stitch_chunk_texts_dedupes_overlap() -> None:
    assert (
        stitch_chunk_texts(
            [
                "сегодня сорок два участника на встрече",
                "сорок два участника на встрече обсудили сроки",
            ]
        )
        == "сегодня сорок два участника на встрече обсудили сроки"
    )
    assert stitch_chunk_texts(["привет", ""]) == "привет"
    assert stitch_chunk_texts([]) == ""


def test_ru_language_helper() -> None:
    assert _is_ru_language("ru") is True
    assert _is_ru_language("ru-RU") is True
    assert _is_ru_language("en") is False
    assert _is_ru_language("en-US") is False


def test_auto_prefers_gigaam_for_ru_when_installed() -> None:
    try:
        import gigaam  # noqa: F401
    except ImportError:
        eng = build_asr_engine(AsrConfig(engine="auto", language="ru"))
        assert eng.name in {"faster_whisper", "mock"}
        return
    eng = build_asr_engine(AsrConfig(engine="auto", language="ru", model="v2_rnnt"))
    assert eng.name == "gigaam"
    assert eng.model == "v2_rnnt"


def test_auto_prefers_whisper_for_english_when_installed() -> None:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return
    eng = build_asr_engine(AsrConfig(engine="auto", language="en", model="small"))
    assert eng.name == "faster_whisper"


def test_longform_threshold_is_25s_at_16k() -> None:
    assert _LONGFORM_SAMPLES == 400_000
    assert abs(_LONGFORM_SAMPLES / 16000 - 25.0) < 1e-6
