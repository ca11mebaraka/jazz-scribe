"""Safe WAV/PCM helpers for selftest and resilience paths."""

from __future__ import annotations

import wave
from pathlib import Path

from jazz_scribe.errors_ru import sample_rate_unusual, wav_corrupt, wav_empty

# Rates commonly seen from browsers / WebRTC; 16 kHz is preferred for ASR.
PREFERRED_SAMPLE_RATE = 16_000
ACCEPTED_SAMPLE_RATES = frozenset({8000, 16000, 22050, 24000, 32000, 44100, 48000})


class AudioIoError(ValueError):
    """WAV/PCM problem with a Russian operator message + hint."""

    def __init__(self, ru_message: str, *, hint: str, code: str) -> None:
        super().__init__(ru_message)
        self.ru_message = ru_message
        self.hint = hint
        self.code = code

    def format(self) -> str:
        return f"{self.ru_message}\n  → {self.hint}"


def read_pcm16_wav(path: Path) -> tuple[bytes, int]:
    """Read mono PCM16 WAV. Raises AudioIoError with RU hint on bad files."""
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = int(wf.getframerate())
            nframes = int(wf.getnframes())
            pcm = wf.readframes(nframes)
    except FileNotFoundError as exc:
        err = wav_corrupt(str(path), f"файл не найден: {exc}")
        raise AudioIoError(err.message, hint=err.hint, code=err.code) from exc
    except wave.Error as exc:
        err = wav_corrupt(str(path), str(exc))
        raise AudioIoError(err.message, hint=err.hint, code=err.code) from exc
    except OSError as exc:
        err = wav_corrupt(str(path), str(exc))
        raise AudioIoError(err.message, hint=err.hint, code=err.code) from exc

    if width != 2:
        err = wav_corrupt(str(path), f"ожидается 16-bit PCM, получено sampwidth={width}")
        raise AudioIoError(err.message, hint=err.hint, code=err.code)
    if channels != 1:
        err = wav_corrupt(str(path), f"ожидается mono, получено channels={channels}")
        raise AudioIoError(err.message, hint=err.hint, code=err.code)
    if nframes <= 0 or not pcm:
        err = wav_empty(str(path))
        raise AudioIoError(err.message, hint=err.hint, code=err.code)
    if rate <= 0:
        err = wav_corrupt(str(path), f"некорректный sample_rate={rate}")
        raise AudioIoError(err.message, hint=err.hint, code=err.code)
    return pcm, rate


def write_pcm16_wav(path: Path, pcm16_le: bytes, sample_rate: int) -> Path:
    """Write mono PCM16 LE WAV. Creates parent dirs."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16_le)
    return path


def warn_unusual_sample_rate(rate: int, *, path: str | None = None) -> str | None:
    """Return RU warning text when rate is unusual; None if preferred/accepted."""
    if rate == PREFERRED_SAMPLE_RATE:
        return None
    if rate in ACCEPTED_SAMPLE_RATES:
        err = sample_rate_unusual(rate=rate, path=path)
        return err.format()
    err = sample_rate_unusual(rate=rate, path=path)
    return err.format()
