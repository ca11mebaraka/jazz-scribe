"""ASR engine selection and profiles (ADR-0002)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class AsrConfig:
    engine: str = "mock"  # mock | gigaam | faster_whisper
    profile: str = "balanced"  # fast | balanced | quality
    model: str | None = None
    device: str = "cpu"
    compute_type: str = "int8"
    vad: str = "energy"  # energy | silero
    language: str = "ru"


PROFILE_MODELS: dict[str, dict[str, str]] = {
    "gigaam": {
        "fast": "e2e_ctc",
        "balanced": "e2e_rnnt",
        "quality": "e2e_rnnt",
    },
    "faster_whisper": {
        "fast": "small",
        "balanced": "small",
        "quality": "large-v3-turbo",
    },
}


def resolve_model(config: AsrConfig) -> str:
    if config.model:
        return config.model
    by_engine = PROFILE_MODELS.get(config.engine, {})
    return by_engine.get(config.profile, "small")
