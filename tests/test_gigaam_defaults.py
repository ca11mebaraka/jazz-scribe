"""GigaAM profile ids, RU-first auto routing, longform threshold helper."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.asr.factory import _is_ru_language, build_asr_engine
from jazz_scribe.asr.gigaam_engine import (
    _CHUNK_SAMPLES,
    _LONGFORM_SAMPLES,
    GigaAMEngine,
    _merge_overlap_text,
    stitch_chunk_texts,
)


def test_gigaam_profile_model_ids() -> None:
    assert resolve_model(AsrConfig(engine="gigaam", profile="fast")) == "v2_ctc"
    assert resolve_model(AsrConfig(engine="gigaam", profile="balanced")) == "v2_rnnt"
    assert resolve_model(AsrConfig(engine="gigaam", profile="quality")) == "v2_rnnt"


def test_chunk_samples_match_default_20s_window() -> None:
    assert _CHUNK_SAMPLES == 320_000
    assert abs(_CHUNK_SAMPLES / 16_000 - 20.0) < 1e-6


def test_longform_product_defaults_are_pause_snap() -> None:
    from jazz_scribe.asr.gigaam_engine import _DEFAULT_OVERLAP_S, _DEFAULT_PAUSE_SNAP_S

    cfg = AsrConfig(engine="gigaam", profile="balanced")
    assert cfg.gigaam_chunk_s == 20.0
    assert cfg.gigaam_chunk_overlap_s == 0.5
    assert cfg.gigaam_chunk_pause_snap_s == 1.0
    assert _DEFAULT_OVERLAP_S == 0.5
    assert _DEFAULT_PAUSE_SNAP_S == 1.0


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


def test_stitch_overlap_ignores_edge_punctuation() -> None:
    """Whisper/GigaAM often attach .,!? to the last overlapped token."""
    assert (
        stitch_chunk_texts(
            [
                "сегодня сорок два участника на встрече.",
                "сорок два участника на встрече обсудили сроки",
            ]
        )
        == "сегодня сорок два участника на встрече. обсудили сроки"
    )
    assert stitch_chunk_texts(["привет мир", "мир, коллеги"]) == "привет мир коллеги"
    assert stitch_chunk_texts(["один два три!", "два три четыре"]) == "один два три! четыре"
    # Exact casefold path still works.
    assert stitch_chunk_texts(["А Б В", "б в г"]) == "А Б В г"
    # Spaced punct-only token still dedupes via exact casefold fallback.
    assert (
        stitch_chunk_texts(["один два три .", "два три . четыре"]) == "один два три . четыре"
    )
    # Unlike punct-only tokens must not false-merge.
    assert stitch_chunk_texts(["один .", ", два"]) == "один . , два"


def test_merge_overlap_text_empty_sides() -> None:
    assert _merge_overlap_text("", "справа") == "справа"
    assert _merge_overlap_text("слева", "") == "слева"
    assert _merge_overlap_text("а б в", "г д") == "а б в г д"


def test_gigaam_init_applies_chunk_window(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(load_model=MagicMock(return_value=MagicMock(name="model")))
    monkeypatch.setitem(sys.modules, "gigaam", fake)
    eng = GigaAMEngine(
        AsrConfig(
            engine="gigaam",
            profile="fast",
            gigaam_chunk_s=25.0,
            gigaam_chunk_overlap_s=2.5,
            gigaam_chunk_pause_snap_s=0.75,
        )
    )
    assert eng.model == "v2_ctc"
    assert eng._chunk_s == 25.0
    assert eng._overlap_s == 2.5
    assert eng._pause_snap_s == 0.75
    assert isinstance(eng.cpu_threads, int) and eng.cpu_threads >= 1
    fake.load_model.assert_called_once_with("v2_ctc")


def test_gigaam_cpu_threads_honors_env(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(load_model=MagicMock(return_value=MagicMock()))
    monkeypatch.setitem(sys.modules, "gigaam", fake)
    monkeypatch.setenv("JAZZ_ASR_CPU_THREADS", "2")
    eng = GigaAMEngine(AsrConfig(engine="gigaam", profile="balanced"))
    assert eng.cpu_threads == 2
    assert eng.model == "v2_rnnt"


@pytest.mark.parametrize(
    ("chunk_s", "overlap_s", "match"),
    [
        (0.0, 0.0, "gigaam_chunk_s must be > 0"),
        (-1.0, 0.0, "gigaam_chunk_s must be > 0"),
        (20.0, -0.1, "gigaam_chunk_overlap_s must be >= 0"),
        (20.0, 20.0, "must be <"),
        (10.0, 12.0, "must be <"),
    ],
)
def test_gigaam_init_rejects_bad_chunk_window(
    monkeypatch: pytest.MonkeyPatch,
    chunk_s: float,
    overlap_s: float,
    match: str,
) -> None:
    fake = SimpleNamespace(load_model=MagicMock(return_value=MagicMock()))
    monkeypatch.setitem(sys.modules, "gigaam", fake)
    with pytest.raises(ValueError, match=match):
        GigaAMEngine(
            AsrConfig(
                engine="gigaam",
                profile="fast",
                gigaam_chunk_s=chunk_s,
                gigaam_chunk_overlap_s=overlap_s,
            )
        )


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


def test_chunk_s_30_clamps_below_longform_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """chunk_s=30 would exceed gigaam single-shot limit without clamp."""
    from jazz_scribe.segmenter import AudioSegment

    calls: list[int] = []

    class FakeModel:
        def transcribe(self, path: str) -> str:
            import wave

            with wave.open(path, "rb") as wf:
                calls.append(wf.getnframes())
            return "ok"

    fake = SimpleNamespace(load_model=MagicMock(return_value=FakeModel()))
    monkeypatch.setitem(sys.modules, "gigaam", fake)
    eng = GigaAMEngine(
        AsrConfig(
            engine="gigaam",
            profile="balanced",
            gigaam_chunk_s=30.0,
            gigaam_chunk_overlap_s=0.0,
        )
    )
    # 40 s of silence @ 16 kHz → must chunk, each window ≤ LONGFORM.
    pcm = b"\x00\x00" * (16_000 * 40)
    seg = AudioSegment(
        participant_id="a",
        seq_start=0,
        seq_end=len(pcm) // 2 - 1,
        sample_rate=16_000,
        pcm16_le=pcm,
    )
    assert eng.transcribe(seg) == "ok"
    assert calls
    assert max(calls) <= _LONGFORM_SAMPLES
