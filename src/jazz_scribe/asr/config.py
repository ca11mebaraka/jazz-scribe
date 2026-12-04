"""ASR engine selection and profiles (ADR-0002)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AsrDecodeOptions:
    language: str
    vad_filter: bool
    beam_size: int
    no_speech_threshold: float
    compression_ratio_threshold: float
    condition_on_previous_text: bool
    initial_prompt: str


@dataclass(slots=True)
class AsrConfig:
    engine: str = "mock"  # mock | gigaam | faster_whisper
    profile: str = "balanced"  # fast | balanced | quality
    model: str | None = None
    device: str = "cpu"
    compute_type: str = "int8"
    vad: str = "energy"  # energy | silero
    language: str = "ru"
    glossary: list[str] | None = None
    initial_prompt: str | None = None


PROFILE_MODELS: dict[str, dict[str, str]] = {
    "gigaam": {
        "fast": "e2e_ctc",
        "balanced": "e2e_rnnt",
        "quality": "e2e_rnnt",
    },
    "faster_whisper": {
        "fast": "small",
        "balanced": "medium",
        "quality": "medium",
    },
}


def resolve_model(config: AsrConfig) -> str:
    if config.model:
        return config.model
    by_engine = PROFILE_MODELS.get(config.engine, {})
    return by_engine.get(config.profile, "small")


def _base_prompt(language: str) -> str:
    if language.lower() == "ru":
        return (
            "Это расшифровка русской деловой встречи в Jazz Scribe. "
            "Пиши аккуратно, без выдуманных фраз и титров."
        )
    return "Transcribe speech verbatim and do not invent text."


def resolve_decode_options(config: AsrConfig) -> AsrDecodeOptions:
    beam_size = 1 if config.profile == "fast" else 3
    no_speech_threshold = 0.45 if config.profile == "quality" else 0.6
    compression_ratio_threshold = 2.2 if config.profile == "quality" else 2.0
    if config.initial_prompt:
        prompt = config.initial_prompt.strip()
    else:
        prompt = _base_prompt(config.language)
    if config.glossary:
        terms = ", ".join(t.strip() for t in config.glossary if t.strip())
        if terms:
            prompt = f"{prompt} Термины: {terms}."
    return AsrDecodeOptions(
        language=config.language,
        vad_filter=True,
        beam_size=beam_size,
        no_speech_threshold=no_speech_threshold,
        compression_ratio_threshold=compression_ratio_threshold,
        condition_on_previous_text=False,
        initial_prompt=prompt,
    )
