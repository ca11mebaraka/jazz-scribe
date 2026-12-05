"""Regression: auto engine must not use PROFILE_MODELS miss → model=small for VAD."""

from __future__ import annotations

from unittest.mock import patch

from jazz_scribe.asr.config import AsrConfig, resolve_decode_options, resolve_model
from jazz_scribe.asr.factory import build_asr_engine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.vad import EnergyVad


def test_resolve_model_auto_ru_uses_gigaam_profiles() -> None:
    assert resolve_model(AsrConfig(engine="auto", profile="fast", language="ru")) == "v2_ctc"
    assert resolve_model(AsrConfig(engine="auto", profile="balanced", language="ru")) == "v2_rnnt"
    assert resolve_model(AsrConfig(engine="auto", profile="quality", language="ru")) == "v2_rnnt"


def test_resolve_model_auto_en_uses_whisper_profiles() -> None:
    assert resolve_model(AsrConfig(engine="auto", profile="fast", language="en")) == "small"
    assert resolve_model(AsrConfig(engine="auto", profile="balanced", language="en")) == "medium"
    assert (
        resolve_model(AsrConfig(engine="auto", profile="quality", language="en"))
        == "large-v3-turbo"
    )


def test_auto_en_quality_decode_uses_turbo_vad_thresholds() -> None:
    opts = resolve_decode_options(AsrConfig(engine="auto", profile="quality", language="en"))
    assert opts.model == "large-v3-turbo"
    assert opts.min_speech_ms == 400
    assert opts.min_chunk_s == 0.8


def test_build_auto_fallback_whisper_rebuilds_vad_for_turbo() -> None:
    """When RU auto falls back to Whisper quality, VAD must use turbo min_speech_ms."""

    class FakeWhisper:
        name = "faster_whisper"
        model = "large-v3-turbo"
        cpu_threads = 2

        def set_profile(self, profile: str) -> None:
            return None

        def transcribe(self, segment):  # noqa: ANN001
            return "ok"

    with (
        patch("jazz_scribe.asr.factory._try_gigaam", return_value=None),
        patch("jazz_scribe.asr.factory._try_faster_whisper", return_value=FakeWhisper()),
    ):
        eng = build_asr_engine(
            AsrConfig(engine="auto", profile="quality", language="ru", vad="energy")
        )
    assert eng.name == "faster_whisper"
    assert isinstance(eng._vad, EnergyVad)
    assert eng._vad.min_speech_ms == 400


def test_build_auto_mock_fallback_still_gated() -> None:
    with (
        patch("jazz_scribe.asr.factory._try_gigaam", return_value=None),
        patch("jazz_scribe.asr.factory._try_faster_whisper", return_value=None),
    ):
        eng = build_asr_engine(AsrConfig(engine="auto", profile="balanced", language="ru"))
    assert eng.name == "mock"
    assert isinstance(eng._inner, MockAsrEngine)
    assert isinstance(eng._vad, EnergyVad)
