"""Local-first TTS providers for selftest (cloud opt-in only)."""

from __future__ import annotations

import array
import shutil
import struct
import subprocess
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Protocol

SAMPLE_RATE = 16_000


class CloudTtsDisabledError(RuntimeError):
    """Raised when cloud TTS is requested but not explicitly allowed."""


class TtsProvider(Protocol):
    name: str

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        """Return path to 16 kHz mono PCM WAV."""


class _BaseProvider(ABC):
    name: str

    @abstractmethod
    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        raise NotImplementedError


def write_silence_wav(
    path: Path, *, duration_ms: int = 500, sample_rate: int = SAMPLE_RATE
) -> Path:
    """Write a valid silent 16-bit mono WAV (CI-friendly stand-in without TTS binary)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(sample_rate * max(1, duration_ms) / 1000))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return path


def _duration_ms_for_text(text: str) -> int:
    # ~12 chars/sec Russian speech + floor for short phrases.
    return max(400, min(12_000, int(len(text.strip()) * 80)))


class SilenceWavProvider(_BaseProvider):
    """Deterministic silent WAV sized by text length (no speech engine required)."""

    name = "silence"

    def __init__(self, *, out_dir: Path) -> None:
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        out = self.out_dir / f"{utterance_id}.wav"
        return write_silence_wav(out, duration_ms=_duration_ms_for_text(text))


class FixtureWavProvider(_BaseProvider):
    """Prefer pre-generated corpus WAV; fall back to another provider."""

    name = "fixture"

    def __init__(
        self,
        *,
        corpus_id: str,
        audio_root: Path,
        fallback: TtsProvider | None = None,
    ) -> None:
        self.corpus_id = corpus_id
        self.audio_root = audio_root
        self.fallback = fallback or SilenceWavProvider(out_dir=audio_root / "_generated")

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        existing = self.audio_root / self.corpus_id / f"{utterance_id}.wav"
        if existing.is_file():
            return existing
        return self.fallback.synthesize(text, utterance_id=utterance_id)


class EspeakNgProvider(_BaseProvider):
    """Local espeak-ng → 16 kHz mono WAV (no admin; system or PATH binary)."""

    name = "espeak-ng"

    def __init__(self, *, out_dir: Path, voice: str = "ru", binary: str | None = None) -> None:
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.voice = voice
        self.binary = binary or shutil.which("espeak-ng") or shutil.which("espeak")
        if not self.binary:
            raise FileNotFoundError("espeak-ng/espeak not found on PATH")

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        raw = self.out_dir / f"{utterance_id}.espeak.wav"
        out = self.out_dir / f"{utterance_id}.wav"
        subprocess.run(
            [self.binary, "-v", self.voice, "-s", "150", text, "-w", str(raw)],
            check=True,
            capture_output=True,
        )
        return ensure_wav_16k_mono(raw, out)


class PiperProvider(_BaseProvider):
    """Local piper TTS when binary + voice model are available."""

    name = "piper"

    def __init__(
        self,
        *,
        out_dir: Path,
        model_path: Path,
        binary: str | None = None,
    ) -> None:
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.model_path = model_path
        self.binary = binary or shutil.which("piper")
        if not self.binary:
            raise FileNotFoundError("piper not found on PATH")
        if not model_path.is_file():
            raise FileNotFoundError(f"piper model not found: {model_path}")

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        out = self.out_dir / f"{utterance_id}.wav"
        subprocess.run(
            [self.binary, "--model", str(self.model_path), "--output_file", str(out)],
            input=text.encode("utf-8"),
            check=True,
            capture_output=True,
        )
        tmp = out.with_suffix(".raw.wav")
        out.replace(tmp)
        return ensure_wav_16k_mono(tmp, out)


class CloudTtsProvider(_BaseProvider):
    """Opt-in cloud TTS stub — disabled unless allow_cloud=True."""

    name = "cloud"

    def __init__(self, *, allow_cloud: bool = False) -> None:
        if not allow_cloud:
            raise CloudTtsDisabledError(
                "Cloud TTS is disabled by default; set selftest.tts.allow_cloud "
                "or pass allow_cloud=True (and provider credentials via env)."
            )

    def synthesize(self, text: str, *, utterance_id: str) -> Path:
        raise NotImplementedError(
            "Cloud TTS provider is opt-in scaffolding only; configure a concrete "
            "backend when allow_cloud is enabled."
        )


def build_tts_provider(
    name: str,
    *,
    out_dir: Path | None = None,
    corpus_id: str = "smoke_ru",
    audio_root: Path | None = None,
    allow_cloud: bool = False,
    piper_model: Path | None = None,
) -> TtsProvider:
    """Factory: silence | fixture | espeak-ng | piper | cloud."""
    key = name.strip().lower().replace("_", "-")
    out = out_dir or Path("meetings") / "selftest-tts"
    if key in {"silence", "silent"}:
        return SilenceWavProvider(out_dir=out)
    if key == "fixture":
        return FixtureWavProvider(
            corpus_id=corpus_id,
            audio_root=audio_root or Path("tests/fixtures/selftest/audio"),
            fallback=SilenceWavProvider(out_dir=out),
        )
    if key in {"espeak", "espeak-ng"}:
        return EspeakNgProvider(out_dir=out)
    if key == "piper":
        if piper_model is None:
            raise ValueError("piper provider requires piper_model path")
        return PiperProvider(out_dir=out, model_path=piper_model)
    if key == "cloud":
        return CloudTtsProvider(allow_cloud=allow_cloud)
    raise ValueError(f"unknown TTS provider: {name!r}")


def ensure_wav_16k_mono(src: Path, dst: Path) -> Path:
    """Force 16 kHz mono PCM16 WAV (ffmpeg if present, else pure Python)."""
    if shutil.which("ffmpeg"):
        return _resample_wav_ffmpeg(src, dst)
    return _resample_wav_python(src, dst)


def _resample_wav_ffmpeg(src: Path, dst: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            str(dst),
        ],
        check=True,
    )
    if src.resolve() != dst.resolve():
        src.unlink(missing_ok=True)
    return dst


def _resample_wav_python(src: Path, dst: Path) -> Path:
    """Linear resample / downmix to 16 kHz mono PCM16 without ffmpeg."""
    with wave.open(str(src), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        n_frames = wf.getnframes()
        frames = wf.readframes(n_frames)
    if width != 2:
        raise ValueError(f"unsupported sample width {width}; need 16-bit PCM")
    # Interleaved int16 → mono
    samples = array.array("h")
    samples.frombytes(frames)
    if channels > 1:
        mono = array.array("h")
        for i in range(0, len(samples), channels):
            chunk = samples[i : i + channels]
            mono.append(int(sum(chunk) / len(chunk)))
        samples = mono
    if rate != SAMPLE_RATE and samples:
        # Linear interpolation
        duration = len(samples) / float(rate)
        out_n = max(1, int(round(duration * SAMPLE_RATE)))
        resampled = array.array("h")
        last = len(samples) - 1
        for i in range(out_n):
            pos = i * (len(samples) - 1) / max(1, out_n - 1)
            i0 = int(pos)
            i1 = min(last, i0 + 1)
            frac = pos - i0
            val = samples[i0] * (1.0 - frac) + samples[i1] * frac
            resampled.append(int(max(-32768, min(32767, round(val)))))
        samples = resampled
    dst.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dst), "wb") as out_wf:
        out_wf.setnchannels(1)
        out_wf.setsampwidth(2)
        out_wf.setframerate(SAMPLE_RATE)
        out_wf.writeframes(samples.tobytes())
    if src.resolve() != dst.resolve():
        src.unlink(missing_ok=True)
    return dst


def wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def wav_max_rms(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        width = wf.getsampwidth()
    if width != 2 or len(frames) < 2:
        return 0.0
    n = len(frames) // 2
    if n == 0:
        return 0.0
    peak = 0
    for i in range(0, len(frames), 2):
        sample = struct.unpack_from("<h", frames, i)[0]
        peak = max(peak, abs(sample))
    return peak / 32768.0
