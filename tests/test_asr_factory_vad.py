from __future__ import annotations

import struct

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.factory import GatedAsrEngine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.vad import EnergyVad


def _pcm_silence(sample_rate: int = 16000, seconds: float = 0.5) -> bytes:
    return b"\x00\x00" * int(sample_rate * seconds)


def _pcm_tone(sample_rate: int = 16000, seconds: float = 0.5, amp: int = 12000) -> bytes:
    n = int(sample_rate * seconds)
    out = bytearray()
    for i in range(n):
        # crude square-ish energy
        sample = amp if (i // 40) % 2 == 0 else -amp
        out.extend(struct.pack("<h", sample))
    return bytes(out)


def test_energy_vad_rejects_silence() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=100)
    assert vad.is_speech(_pcm_silence(), 16000) is False
    assert vad.is_speech(_pcm_tone(), 16000) is True


def test_gated_mock_skips_silence_lines() -> None:
    engine = GatedAsrEngine(MockAsrEngine(), EnergyVad())
    silent = AudioSegment("alice", 0, 0, 16000, _pcm_silence())
    assert engine.transcribe(silent) == ""
    voiced = AudioSegment("alice", 0, 0, 16000, _pcm_tone())
    assert engine.transcribe(voiced)


def test_gated_boosts_quiet_speech_before_vad() -> None:
    """Near-silent but non-zero PCM must reach ASR after soft preamp."""
    quiet = _pcm_tone(seconds=0.5, amp=100)  # RMS ~0.003 < EnergyVad 0.01
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=100)
    assert vad.is_speech(quiet, 16000) is False
    seen: list[bytes] = []

    class _Capture(MockAsrEngine):
        def transcribe(self, segment: AudioSegment) -> str:  # type: ignore[override]
            seen.append(segment.pcm16_le)
            return "ok"

    engine = GatedAsrEngine(_Capture(), vad)
    assert engine.transcribe(AudioSegment("alice", 0, 0, 16000, quiet)) == "ok"
    assert seen and vad.is_speech(seen[0], 16000) is True


def test_build_mock_and_auto_fallback() -> None:
    mock = build_asr_engine(AsrConfig(engine="mock"))
    assert mock.name == "mock"
    auto = build_asr_engine(AsrConfig(engine="auto"))
    # Without optional extras installed in CI, auto → mock
    assert auto.name in {"mock", "gigaam", "faster_whisper"}


def test_missing_optional_engine_raises() -> None:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError):
            build_asr_engine(AsrConfig(engine="faster_whisper"))
    else:
        pytest.skip("faster-whisper installed in this environment")
