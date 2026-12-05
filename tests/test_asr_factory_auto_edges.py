"""ASR factory: auto engine order, unknown engines, gated set_profile."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.factory import GatedAsrEngine, _is_ru_language, build_asr_engine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.vad import EnergyVad


def test_unknown_engine_raises() -> None:
    with pytest.raises(ValueError, match="unknown asr engine"):
        build_asr_engine(AsrConfig(engine="not-a-real-engine"))


def test_ru_language_variants() -> None:
    assert _is_ru_language(None) is True  # product default language
    assert _is_ru_language("") is True
    assert _is_ru_language("RU") is True
    assert _is_ru_language("ru_RU") is True
    assert _is_ru_language("de") is False


def test_auto_falls_back_to_mock_when_engines_missing() -> None:
    with (
        patch("jazz_scribe.asr.factory._try_gigaam", return_value=None),
        patch("jazz_scribe.asr.factory._try_faster_whisper", return_value=None),
    ):
        eng = build_asr_engine(AsrConfig(engine="auto", language="ru"))
    assert eng.name == "mock"


def test_auto_en_tries_whisper_before_gigaam() -> None:
    calls: list[str] = []

    def whisper(_cfg):
        calls.append("whisper")
        return None

    def giga(_cfg):
        calls.append("gigaam")
        return None

    with (
        patch("jazz_scribe.asr.factory._try_faster_whisper", side_effect=whisper),
        patch("jazz_scribe.asr.factory._try_gigaam", side_effect=giga),
    ):
        eng = build_asr_engine(AsrConfig(engine="auto", language="en-US"))
    assert calls == ["whisper", "gigaam"]
    assert eng.name == "mock"


def test_auto_ru_tries_gigaam_before_whisper() -> None:
    calls: list[str] = []

    def whisper(_cfg):
        calls.append("whisper")
        return None

    def giga(_cfg):
        calls.append("gigaam")
        return None

    with (
        patch("jazz_scribe.asr.factory._try_faster_whisper", side_effect=whisper),
        patch("jazz_scribe.asr.factory._try_gigaam", side_effect=giga),
    ):
        eng = build_asr_engine(AsrConfig(engine="auto", language="ru"))
    assert calls == ["gigaam", "whisper"]
    assert eng.name == "mock"


def test_auto_ru_stops_after_first_success() -> None:
    mock = MockAsrEngine()
    with (
        patch("jazz_scribe.asr.factory._try_gigaam", return_value=mock),
        patch("jazz_scribe.asr.factory._try_faster_whisper") as whisper,
    ):
        eng = build_asr_engine(AsrConfig(engine="auto", language="ru"))
    whisper.assert_not_called()
    assert eng.name == "mock"


def test_gated_set_profile_forwards_when_supported() -> None:
    inner = MagicMock()
    inner.name = "mock"
    inner.model = "small"
    inner.cpu_threads = 2

    def _set(profile: str) -> None:
        inner.model = f"model-for-{profile}"

    inner.set_profile = _set
    gated = GatedAsrEngine(inner, EnergyVad())
    gated.set_profile("fast")
    assert gated.model == "model-for-fast"
    assert gated.cpu_threads == 2


def test_gated_set_profile_noop_without_setter() -> None:
    inner = MockAsrEngine()
    gated = GatedAsrEngine(inner, EnergyVad())
    gated.set_profile("quality")  # must not raise
    assert gated.name == "mock"


def test_try_helpers_return_none_on_import_error() -> None:
    from jazz_scribe.asr.factory import _try_faster_whisper, _try_gigaam

    cfg = AsrConfig(engine="auto", language="ru")
    with patch(
        "jazz_scribe.asr.gigaam_engine.GigaAMEngine",
        side_effect=ImportError("no gigaam"),
        create=True,
    ):
        # Patch at import site used inside _try_gigaam
        with patch.dict("sys.modules", {"jazz_scribe.asr.gigaam_engine": None}):
            assert _try_gigaam(cfg) is None

    with patch.dict("sys.modules", {"jazz_scribe.asr.faster_whisper_engine": None}):
        assert _try_faster_whisper(cfg) is None


def test_explicit_gigaam_engine_raises_when_missing() -> None:
    try:
        import gigaam  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError):
            build_asr_engine(AsrConfig(engine="gigaam"))
    else:
        pytest.skip("gigaam installed in this environment")
