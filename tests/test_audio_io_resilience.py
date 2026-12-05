"""Empty / corrupt WAV and unusual sample rates — RU errors with hints."""

from __future__ import annotations

import struct
import wave
from pathlib import Path

import pytest

from jazz_scribe.audio_io import (
    AudioIoError,
    read_pcm16_wav,
    warn_unusual_sample_rate,
)
from jazz_scribe.selftest.tts import write_silence_wav


def test_read_valid_wav(tmp_path: Path) -> None:
    path = write_silence_wav(tmp_path / "ok.wav", duration_ms=200, sample_rate=16_000)
    pcm, rate = read_pcm16_wav(path)
    assert rate == 16_000
    assert len(pcm) > 0


def test_empty_wav_raises_ru_error(tmp_path: Path) -> None:
    path = tmp_path / "empty.wav"
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"")
    with pytest.raises(AudioIoError) as ei:
        read_pcm16_wav(path)
    assert ei.value.code == "wav_empty"
    assert "→" in ei.value.format()
    assert "пуст" in ei.value.ru_message.lower() or "Пуст" in ei.value.ru_message


def test_corrupt_wav_raises_ru_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.wav"
    path.write_bytes(b"not-a-wav-file")
    with pytest.raises(AudioIoError) as ei:
        read_pcm16_wav(path)
    assert ei.value.code == "wav_corrupt"
    assert "WAV" in ei.value.ru_message or "wav" in ei.value.ru_message.lower()


def test_stereo_rejected(tmp_path: Path) -> None:
    path = tmp_path / "stereo.wav"
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(struct.pack("<hh", 0, 0) * 100)
    with pytest.raises(AudioIoError) as ei:
        read_pcm16_wav(path)
    assert ei.value.code == "wav_corrupt"
    assert "mono" in ei.value.ru_message.lower()


def test_unusual_sample_rate_warning() -> None:
    assert warn_unusual_sample_rate(16_000) is None
    warn = warn_unusual_sample_rate(48_000, path="x.wav")
    assert warn is not None
    assert "48000" in warn
    assert "→" in warn


def test_nonstandard_rate_still_readable(tmp_path: Path) -> None:
    path = write_silence_wav(tmp_path / "48k.wav", duration_ms=100, sample_rate=48_000)
    pcm, rate = read_pcm16_wav(path)
    assert rate == 48_000
    assert len(pcm) > 0
    assert warn_unusual_sample_rate(rate, path=str(path)) is not None
