"""Safe WAV/PCM helpers for selftest and resilience paths."""

from __future__ import annotations

import os
import struct
import wave
from pathlib import Path

from jazz_scribe.errors_ru import sample_rate_unusual, wav_corrupt, wav_empty
from jazz_scribe.win_path import ensure_artifact_path

# Rates commonly seen from browsers / WebRTC; 16 kHz is preferred for ASR.
PREFERRED_SAMPLE_RATE = 16_000
ACCEPTED_SAMPLE_RATES = frozenset({8000, 16000, 22050, 24000, 32000, 44100, 48000})

# Canonical 44-byte PCM16 mono WAV header (sizes patched later for crash recovery).
_WAV_HDR_SIZE = 44


def _pcm16_wav_header(sample_rate: int, data_bytes: int) -> bytes:
    rate = int(sample_rate)
    channels = 1
    width = 2
    byte_rate = rate * channels * width
    block_align = channels * width
    riff_size = 36 + max(0, int(data_bytes))
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        riff_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        rate,
        byte_rate,
        block_align,
        width * 8,
        b"data",
        max(0, int(data_bytes)),
    )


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
    path = ensure_artifact_path(Path(path))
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
    except (wave.Error, EOFError) as exc:
        err = wav_corrupt(str(path), str(exc) or "пустой wav")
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
    path = ensure_artifact_path(Path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16_le)
    return path


def wav_duration_seconds(path: Path) -> float:
    """Duration from header (+ recovered size); 0 if unreadable."""
    try:
        pcm, rate = read_pcm16_wav(path)
    except AudioIoError:
        if recover_wav_header(path) is None:
            return 0.0
        try:
            pcm, rate = read_pcm16_wav(path)
        except AudioIoError:
            return 0.0
    if rate <= 0:
        return 0.0
    return len(pcm) / (2 * rate)


def recover_wav_header(path: Path, *, sample_rate: int | None = None) -> Path | None:
    """Patch RIFF/data sizes after SIGKILL mid-write (streaming recorder).

    Accepts files that start with a RIFF/WAVE header but have stale or zero
    chunk sizes, or a truncated write that left PCM after a 44-byte header.
    Returns ``path`` when repaired, ``None`` when the file is not recoverable.
    """
    path = ensure_artifact_path(Path(path))
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if len(raw) < _WAV_HDR_SIZE:
        return None
    if raw[0:4] != b"RIFF" or raw[8:12] != b"WAVE":
        return None
    data_bytes = len(raw) - _WAV_HDR_SIZE
    if data_bytes < 2:
        return None
    # Prefer rate from existing header when sane; else caller override / 16k.
    try:
        rate = struct.unpack_from("<I", raw, 24)[0]
    except struct.error:
        rate = 0
    if rate <= 0:
        rate = int(sample_rate or PREFERRED_SAMPLE_RATE)
    header = _pcm16_wav_header(rate, data_bytes - (data_bytes % 2))
    # Keep even PCM payload only.
    payload = raw[_WAV_HDR_SIZE : _WAV_HDR_SIZE + (data_bytes - (data_bytes % 2))]
    path.write_bytes(header + payload)
    return path


class StreamingWavWriter:
    """Append PCM while keeping a recoverable WAV header (SIGKILL-safe).

    Header sizes are rewritten on each flush so a hard kill still leaves a
    readable file after :func:`recover_wav_header` (often already valid).

    If ``path`` already holds a matching PCM16 mono WAV (e.g. process resume
    on the same meeting folder), open it for append instead of truncating —
    otherwise prior recordings are wiped on restart.
    """

    def __init__(self, path: Path, sample_rate: int) -> None:
        self.path = ensure_artifact_path(Path(path))
        self.sample_rate = int(sample_rate)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # A later open at another rate (input device change, or resume after
        # the ASR rate moved) must not truncate the recording already on disk.
        other = self._header_sample_rate()
        if other is not None and other != self.sample_rate:
            self.path = self.path.with_name(
                f"{self.path.stem}-{self.sample_rate}{self.path.suffix}"
            )
        resumed = self._try_open_existing()
        if resumed:
            return
        self._data_bytes = 0
        self._fh = self.path.open("wb")
        self._fh.write(_pcm16_wav_header(self.sample_rate, 0))
        self._fh.flush()

    def _header_sample_rate(self) -> int | None:
        """Sample rate of an existing PCM WAV, or None when the file is not one."""
        if not self.path.is_file():
            return None
        try:
            raw = self.path.read_bytes()
        except OSError:
            return None
        if len(raw) < _WAV_HDR_SIZE or raw[0:4] != b"RIFF" or raw[8:12] != b"WAVE":
            return None
        try:
            return int(struct.unpack_from("<I", raw, 24)[0])
        except struct.error:
            return None

    def _try_open_existing(self) -> bool:
        """Resume an on-disk WAV when sample rate matches; else False."""
        if not self.path.is_file():
            return False
        try:
            size = self.path.stat().st_size
        except OSError:
            return False
        if size < _WAV_HDR_SIZE:
            return False
        # Best-effort header repair after SIGKILL before measuring payload.
        recover_wav_header(self.path, sample_rate=self.sample_rate)
        try:
            raw = self.path.read_bytes()
        except OSError:
            return False
        if len(raw) < _WAV_HDR_SIZE:
            return False
        if raw[0:4] != b"RIFF" or raw[8:12] != b"WAVE":
            return False
        try:
            rate = struct.unpack_from("<I", raw, 24)[0]
            data_bytes = struct.unpack_from("<I", raw, 40)[0]
        except struct.error:
            return False
        if int(rate) != self.sample_rate:
            return False
        # Prefer file size if header data chunk is stale/short.
        payload = len(raw) - _WAV_HDR_SIZE
        payload -= payload % 2
        if payload < 0:
            return False
        if data_bytes <= 0 or data_bytes > payload:
            data_bytes = payload
        data_bytes -= data_bytes % 2
        try:
            fh = self.path.open("r+b")
        except OSError:
            return False
        fh.seek(0)
        fh.write(_pcm16_wav_header(self.sample_rate, data_bytes))
        fh.seek(0, os.SEEK_END)
        fh.flush()
        self._fh = fh
        self._data_bytes = data_bytes
        return True

    def write_pcm(self, pcm16_le: bytes) -> None:
        if not pcm16_le:
            return
        chunk = pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)]
        if not chunk:
            return
        self._fh.write(chunk)
        self._data_bytes += len(chunk)
        # Patch header in-place so crash mid-meeting keeps duration/rate.
        self._fh.flush()
        pos = self._fh.tell()
        self._fh.seek(0)
        self._fh.write(_pcm16_wav_header(self.sample_rate, self._data_bytes))
        self._fh.seek(pos)
        self._fh.flush()

    def close(self) -> Path:
        try:
            self._fh.seek(0)
            self._fh.write(_pcm16_wav_header(self.sample_rate, self._data_bytes))
            self._fh.flush()
        finally:
            self._fh.close()
        return self.path

    def __enter__(self) -> StreamingWavWriter:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def warn_unusual_sample_rate(rate: int, *, path: str | None = None) -> str | None:
    """Return RU warning text when rate is unusual; None if preferred/accepted."""
    if rate == PREFERRED_SAMPLE_RATE:
        return None
    if rate in ACCEPTED_SAMPLE_RATES:
        err = sample_rate_unusual(rate=rate, path=path)
        return err.format()
    err = sample_rate_unusual(rate=rate, path=path)
    return err.format()
