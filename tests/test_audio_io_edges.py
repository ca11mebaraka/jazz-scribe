"""Empty / corrupt / unusual WAV edge cases for audio_io."""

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


def _write_wav(
    path: Path,
    *,
    rate: int = 16000,
    channels: int = 1,
    sampwidth: int = 2,
    frames: bytes | None = None,
    nframes: int | None = None,
) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(rate)
        data = frames if frames is not None else (b"\x00\x00" * (nframes or 1600))
        wf.writeframes(data)


def test_read_valid_mono_pcm16(tmp_path: Path) -> None:
    path = tmp_path / "ok.wav"
    pcm = struct.pack("<h", 1000) * 800
    _write_wav(path, frames=pcm)
    got, rate = read_pcm16_wav(path)
    assert rate == 16000
    assert got == pcm


def test_read_empty_wav_raises(tmp_path: Path) -> None:
    path = tmp_path / "empty.wav"
    _write_wav(path, frames=b"")
    with pytest.raises(AudioIoError) as ei:
        read_pcm16_wav(path)
    assert ei.value.code
    assert "→" in ei.value.format()


def test_read_stereo_raises(tmp_path: Path) -> None:
    path = tmp_path / "stereo.wav"
    # 2 channels * 2 bytes * 100 samples
    _write_wav(path, channels=2, frames=b"\x00\x00\x00\x00" * 100)
    with pytest.raises(AudioIoError, match="mono|channels|ожидается"):
        read_pcm16_wav(path)


def test_read_missing_file(tmp_path: Path) -> None:
    with pytest.raises(AudioIoError):
        read_pcm16_wav(tmp_path / "missing.wav")


def test_read_corrupt_bytes(tmp_path: Path) -> None:
    path = tmp_path / "bad.wav"
    path.write_bytes(b"not a wav file at all")
    with pytest.raises(AudioIoError):
        read_pcm16_wav(path)


def test_warn_unusual_sample_rate() -> None:
    assert warn_unusual_sample_rate(16000) is None
    assert warn_unusual_sample_rate(48000) is not None
    assert warn_unusual_sample_rate(12345) is not None
