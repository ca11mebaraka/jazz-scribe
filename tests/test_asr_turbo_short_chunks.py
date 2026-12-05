"""Short-chunk turbo hallucination guards (synthetic PCM, mocked Whisper)."""

from __future__ import annotations

import struct
from types import SimpleNamespace

import pytest

from jazz_scribe.asr.config import AsrConfig, resolve_decode_options
from jazz_scribe.asr.postprocess import clean_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.vad import EnergyVad, build_vad


def _pcm_silence(sample_rate: int = 16000, seconds: float = 0.4) -> bytes:
    return b"\x00\x00" * int(sample_rate * seconds)


def _pcm_tone(sample_rate: int = 16000, seconds: float = 0.4, amp: int = 10000) -> bytes:
    n = int(sample_rate * seconds)
    out = bytearray()
    for i in range(n):
        sample = amp if (i // 40) % 2 == 0 else -amp
        out.extend(struct.pack("<h", sample))
    return bytes(out)


def test_turbo_vad_rejects_short_blip() -> None:
    opts = resolve_decode_options(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    vad = build_vad("energy", min_speech_ms=opts.min_speech_ms)
    assert vad.is_speech(_pcm_tone(seconds=0.2), 16000) is False
    assert vad.is_speech(_pcm_tone(seconds=0.6), 16000) is True


def test_turbo_min_chunk_would_drop_subsecond_audio() -> None:
    opts = resolve_decode_options(
        AsrConfig(engine="faster_whisper", profile="quality", model="large-v3-turbo")
    )
    duration = 0.5
    assert duration < opts.min_chunk_s


def test_engine_skips_short_chunk_before_decode(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    class FakeModel:
        last_kwargs: dict | None = None

        def __init__(self, *args, **kwargs) -> None:
            FakeModel.last_kwargs = kwargs
            self.calls = 0

        def transcribe(self, *args, **kwargs):
            self.calls += 1
            return iter([SimpleNamespace(text="Продолжение следует")]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "16000")
    monkeypatch.setattr(
        "jazz_scribe.asr.faster_whisper_engine.ensure_whisper_model_dir",
        lambda model, root, **kw: root / model,
    )

    from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

    engine = FasterWhisperEngine(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    assert FakeModel.last_kwargs is not None
    assert FakeModel.last_kwargs.get("cpu_threads", 0) >= 1
    assert FakeModel.last_kwargs.get("num_workers") == 1
    short = AudioSegment("alice", 0, 0, 16000, _pcm_tone(seconds=0.4))
    assert engine.transcribe(short) == ""
    assert engine._whisper.calls == 0


def test_engine_set_profile_fast_reloads_small(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    class FakeModel:
        inits: list[str] = []

        def __init__(self, path, *args, **kwargs) -> None:
            FakeModel.inits.append(str(path))

        def transcribe(self, *args, **kwargs):
            return iter([]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "16000")
    monkeypatch.setattr(
        "jazz_scribe.asr.faster_whisper_engine.ensure_whisper_model_dir",
        lambda model, root, **kw: root / model,
    )

    from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

    FakeModel.inits.clear()
    engine = FasterWhisperEngine(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    assert engine.model == "large-v3-turbo"
    engine.set_profile("fast")
    assert engine.model == "small"
    assert any("small" in p for p in FakeModel.inits)


def test_engine_postfilters_hallucination_when_numpy_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sys

    np = pytest.importorskip("numpy")

    class FakeModel:
        def __init__(self, *args, **kwargs) -> None:
            self.calls = 0

        def transcribe(self, *args, **kwargs):
            self.calls += 1
            return iter([SimpleNamespace(text="Продолжение следует")]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "16000")
    monkeypatch.setattr(
        "jazz_scribe.asr.faster_whisper_engine.ensure_whisper_model_dir",
        lambda model, root, **kw: root / model,
    )

    from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

    engine = FasterWhisperEngine(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    long_enough = AudioSegment("alice", 0, 0, 16000, _pcm_tone(seconds=1.0))
    assert engine.transcribe(long_enough) == ""
    assert engine._whisper.calls == 1
    assert np is not None


def test_silence_energy_gate_before_asr() -> None:
    vad = EnergyVad(min_speech_ms=400)
    assert vad.is_speech(_pcm_silence(seconds=1.0), 16000) is False


def test_turbo_postfilter_on_synthetic_hallucinations() -> None:
    samples = [
        ("Продолжение следует", 0.9),
        ("да " * 12, 0.7),
        ("субтитры создавал Dima", 1.0),
        ("Редактор субтитров А.Семкин Корректор А.Егорова", 1.2),
        ("Спасибо за просмотр", 1.0),
        ("Подписывайтесь на канал", 1.0),
        ("DimaTorzok", 0.8),
        ("Угу", 0.5),
        ("нужно согласовать сроки поставки", 2.0),
    ]
    kept = []
    for text, dur in samples:
        out = clean_asr_text(
            text.strip(),
            profile="balanced",
            segment_duration_s=dur,
            model="large-v3-turbo",
        )
        if out:
            kept.append(out)
    assert kept == ["Угу", "нужно согласовать сроки поставки"]


def test_low_energy_drops_long_hallucination_keeps_backchannel() -> None:
    assert (
        clean_asr_text(
            "Редактор субтитров А.Семкин",
            profile="balanced",
            segment_duration_s=1.0,
            model="large-v3-turbo",
            pcm_rms_value=0.004,
        )
        == ""
    )
    assert (
        clean_asr_text(
            "Угу",
            profile="balanced",
            segment_duration_s=0.4,
            model="large-v3-turbo",
            pcm_rms_value=0.004,
        )
        == "Угу"
    )


def test_no_speech_and_logprob_gates() -> None:
    assert (
        clean_asr_text(
            "какая-то фраза на тишине",
            profile="balanced",
            segment_duration_s=1.0,
            model="large-v3-turbo",
            no_speech_prob=0.8,
        )
        == ""
    )
    assert (
        clean_asr_text(
            "важный доклад по поставкам",
            profile="balanced",
            segment_duration_s=2.0,
            model="large-v3-turbo",
            avg_logprob=-1.2,
        )
        == ""
    )
    # Short real phrase: logprob gate needs >=4 words (do not wipe).
    assert (
        clean_asr_text(
            "важный тезис",
            profile="balanced",
            segment_duration_s=1.0,
            model="large-v3-turbo",
            avg_logprob=-1.06,
            pcm_rms_value=0.05,
        )
        == "важный тезис"
    )
    assert (
        clean_asr_text(
            "согласовать сроки поставки с подрядчиком",
            profile="balanced",
            segment_duration_s=2.0,
            model="large-v3-turbo",
            avg_logprob=-0.4,
            no_speech_prob=0.2,
            pcm_rms_value=0.05,
        )
        == "согласовать сроки поставки с подрядчиком"
    )


def test_regex_does_not_drop_real_speech_with_keyword() -> None:
    """Unbounded regex must not kill real utterances that mention a cue word."""
    kept = clean_asr_text(
        "после доклада были аплодисменты коллег",
        profile="balanced",
        segment_duration_s=2.0,
        model="large-v3-turbo",
        pcm_rms_value=0.05,
    )
    assert kept == "после доклада были аплодисменты коллег"


def test_caption_dump_still_filtered() -> None:
    assert (
        clean_asr_text(
            "Редактор субтитров А.Семкин Корректор А.Егорова",
            profile="balanced",
            segment_duration_s=1.0,
            model="large-v3-turbo",
        )
        == ""
    )


def test_energy_vad_default_allows_soft_backchannel() -> None:
    """Soft square wave ~RMS 0.009–0.012 must still pass default EnergyVad."""
    import array
    import math

    # amp=330 → RMS ≈ 0.010 (above restored 0.01 threshold).
    amp = 330
    samples = array.array("h", [amp if (i // 40) % 2 == 0 else -amp for i in range(8000)])
    pcm = samples.tobytes()
    vad = EnergyVad(min_speech_ms=100)
    assert vad.is_speech(pcm, 16000) is True
    # Document soft floor: amp=300 → RMS≈0.009 still below threshold (expected).
    soft = array.array("h", [300 if (i // 40) % 2 == 0 else -300 for i in range(8000)])
    rms = math.sqrt(sum((s / 32768.0) ** 2 for s in soft) / len(soft))
    assert rms < 0.01
