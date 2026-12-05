"""Voice activity gate before ASR (energy + optional Silero)."""

from __future__ import annotations

import array
import math
import os
from typing import Any


class EnergyVad:
    """Lightweight RMS energy gate — always available, no native deps."""

    def __init__(self, *, rms_threshold: float = 0.01, min_speech_ms: int = 200) -> None:
        # Slightly stricter default RMS cuts Whisper silence hallucinations.
        self.rms_threshold = rms_threshold
        self.min_speech_ms = min_speech_ms

    def is_speech(self, pcm16_le: bytes, sample_rate: int) -> bool:
        if len(pcm16_le) < 4:
            return False
        samples = array.array("h")
        samples.frombytes(pcm16_le)
        if not samples:
            return False
        acc = 0.0
        for s in samples:
            acc += (s / 32768.0) ** 2
        rms = math.sqrt(acc / len(samples))
        duration_ms = int(len(samples) / max(sample_rate, 1) * 1000)
        return rms >= self.rms_threshold and duration_ms >= self.min_speech_ms


def silero_env_enabled(env: dict[str, str] | None = None) -> bool:
    """True when JAZZ_SILERO requests optional Silero model load."""
    source = env if env is not None else os.environ
    return str(source.get("JAZZ_SILERO", "")).lower() in {"1", "true", "yes"}


def load_silero_model(torch_mod: Any) -> Any | None:
    """Load Silero VAD via torch.hub; None on any failure."""
    try:
        model, _utils = torch_mod.hub.load(
            repo_or_dir="snakers4/silero-vad",
            model="silero_vad",
            trust_repo=True,
        )
        return model
    except Exception as exc:  # noqa: BLE001 — optional torch.hub path
        import logging

        logging.getLogger("jazz_scribe.vad").debug(
            "silero model load failed: %s: %s", type(exc).__name__, exc
        )
        return None


class SileroVad:
    """Optional Silero VAD via torch/torchaudio if installed; else falls back to energy."""

    def __init__(self) -> None:
        self._energy = EnergyVad()
        self._model = None
        self._torch = None
        try:
            import torch  # type: ignore

            self._torch = torch
            if silero_env_enabled():
                self._model = load_silero_model(torch)
        except Exception as exc:  # noqa: BLE001 — torch optional
            import logging

            logging.getLogger("jazz_scribe.vad").debug(
                "silero init failed: %s: %s", type(exc).__name__, exc
            )
            self._model = None
            self._torch = None

    def is_speech(self, pcm16_le: bytes, sample_rate: int) -> bool:
        if self._model is None or self._torch is None:
            return self._energy.is_speech(pcm16_le, sample_rate)
        # Silero expects float32 waveform; keep path best-effort.
        try:
            samples = array.array("h")
            samples.frombytes(pcm16_le)
            tensor = self._torch.tensor(samples, dtype=self._torch.float32) / 32768.0
            if sample_rate != 16000:
                return self._energy.is_speech(pcm16_le, sample_rate)
            speech_prob = self._model(tensor, sample_rate).item()
            return float(speech_prob) >= 0.5
        except Exception as exc:  # noqa: BLE001 — fall back to energy VAD
            import logging

            logging.getLogger("jazz_scribe.vad").debug(
                "silero infer failed: %s: %s", type(exc).__name__, exc
            )
            return self._energy.is_speech(pcm16_le, sample_rate)


def build_vad(name: str = "energy", *, min_speech_ms: int = 200) -> EnergyVad | SileroVad:
    if name == "silero":
        vad = SileroVad()
        vad._energy = EnergyVad(min_speech_ms=min_speech_ms)
        return vad
    return EnergyVad(min_speech_ms=min_speech_ms)
