"""ASR engine selection and profiles (ADR-0002)."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

from jazz_scribe.asr.memory import MODEL_RAM_MB, recommend_fallback_model

# Re-export for callers/tests.
__all__ = [
    "AsrConfig",
    "AsrDecodeOptions",
    "GIGAAM_DISK_MB",
    "MODEL_RAM_MB",
    "PROFILE_MODELS",
    "estimate_profile_disk_mb",
    "resolve_decode_options",
    "resolve_model",
    "select_whisper_model",
    "warn_high_memory_model",
]


# Approximate on-disk pack sizes (MB) for docs / --fetch-models messaging.
# Whisper = CT2 int8; GigaAM v2_rnnt checkpoint ≈449 MiB when used via auto/RU.
PROFILE_DISK_MB: dict[str, int] = {
    "fast": 500,  # faster-whisper small (or ~450 if GigaAM v2_ctc)
    "balanced": 1500,  # Whisper medium fallback; GigaAM v2_rnnt ≈450 when installed
    "quality": 1700,  # Whisper large-v3-turbo (opt-in); GigaAM still preferred on auto/RU
    "smoke": 0,
}
GIGAAM_DISK_MB: dict[str, int] = {
    "v2_ctc": 450,
    "v2_rnnt": 450,
}


@dataclass(frozen=True, slots=True)
class AsrDecodeOptions:
    language: str
    vad_filter: bool
    beam_size: int
    no_speech_threshold: float
    compression_ratio_threshold: float
    condition_on_previous_text: bool
    initial_prompt: str
    model: str
    min_chunk_s: float
    min_speech_ms: int
    vad_parameters: dict[str, float | int] = field(default_factory=dict)
    temperature: float = 0.0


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
    low_memory: bool = False
    # Post-ASR polish (numbers + term glossary). Default on after golden eval gate.
    polish: bool = True
    polish_numbers: bool = True
    polish_glossary: bool = True
    polish_glossary_path: str | None = None
    # GigaAM portable longform (>25 s). Promoted 2026-12-06 (pause-snap hillclimb):
    # 20 s windows, 0.5 s overlap + stitch dedupe, ±1 s pause snap at cuts.
    gigaam_chunk_s: float = 20.0
    gigaam_chunk_overlap_s: float = 0.5
    # Snap chunk ends to a low-energy pause within ±this many seconds of the
    # nominal cut (0 = disabled / fixed boundaries).
    gigaam_chunk_pause_snap_s: float = 1.0
    # Optional Whisper decode overrides (None → profile defaults).
    beam_size: int | None = None
    temperature: float | None = None


PROFILE_MODELS: dict[str, dict[str, str]] = {
    "gigaam": {
        # Official gigaam package ids (aliases: ctc→v2_ctc, rnnt→v2_rnnt).
        # Legacy e2e_* names are invalid and raise at load_model.
        "fast": "v2_ctc",
        "balanced": "v2_rnnt",
        "quality": "v2_rnnt",
    },
    "faster_whisper": {
        # RU SOVA: medium beats large-v3-turbo on WER and needs less RAM (~2–3 GB vs ~5 GB).
        # turbo remains available via profile=quality or --asr-model large-v3-turbo.
        "fast": "small",
        "balanced": "medium",
        "quality": "large-v3-turbo",
    },
}


def estimate_profile_disk_mb(profile: str) -> int:
    return PROFILE_DISK_MB.get(profile, 0)


def _preferred_engine_for_auto(language: str | None) -> str:
    """Mirror factory auto order: RU → gigaam profiles; else Whisper."""
    lang = (language or "ru").strip().lower()
    if lang == "ru" or lang.startswith("ru-") or lang.startswith("ru_"):
        return "gigaam"
    return "faster_whisper"


def resolve_model(config: AsrConfig) -> str:
    if config.model:
        return config.model
    engine = config.engine
    if engine == "auto":
        # Decode/VAD thresholds must follow the preferred real engine, not the
        # missing ``PROFILE_MODELS["auto"]`` key (which previously fell to ``small``).
        engine = _preferred_engine_for_auto(config.language)
    by_engine = PROFILE_MODELS.get(engine, {})
    return by_engine.get(config.profile, "small")


def select_whisper_model(
    config: AsrConfig,
    *,
    available_ram_mb: int | None = None,
) -> tuple[str, str]:
    """Resolve Whisper model with optional RAM / low-memory fallback.

    Returns (model_name, reason) where reason is ``explicit``, ``profile``,
    ``low_memory``, or a ``ram_fallback:*`` token.
    """
    if config.model:
        return config.model, "explicit"

    requested = resolve_model(config)
    if config.low_memory:
        if requested == "large-v3-turbo":
            return "medium", "low_memory"
        if requested == "medium":
            return "small", "low_memory"

    from jazz_scribe.asr import memory as _memory

    probed = available_ram_mb if available_ram_mb is not None else _memory.available_ram_mb()
    chosen = recommend_fallback_model(requested, available_ram_mb=probed)
    if chosen != requested:
        return chosen, f"ram_fallback:{requested}->{chosen}"
    return requested, "profile"


def warn_high_memory_model(model: str) -> None:
    need = MODEL_RAM_MB.get(model)
    if need is None or need < 5000:
        return
    print(
        f"jazz-scribe: ASR model {model!r} typically needs ~{need / 1024:.1f} GB RAM "
        f"(~{need} MB peak). Use --asr-low-memory or --asr-model medium|small on "
        f"machines with less free memory.",
        file=sys.stderr,
    )


def _base_prompt(language: str) -> str:
    if language.lower() == "ru":
        return (
            "Это расшифровка русской деловой встречи в Jazz Scribe. "
            "Пиши аккуратно, без выдуманных фраз и титров."
        )
    return "Transcribe speech verbatim and do not invent text."


def resolve_decode_options(config: AsrConfig) -> AsrDecodeOptions:
    model = resolve_model(config)
    is_turbo = model == "large-v3-turbo" or "turbo" in model
    beam_size = (
        int(config.beam_size)
        if config.beam_size is not None
        else (1 if config.profile == "fast" else 3)
    )
    temperature = 0.0 if config.temperature is None else float(config.temperature)

    if is_turbo:
        # Stricter silence / compression gates for short-chunk turbo hallucinations.
        no_speech_threshold = 0.7 if config.profile != "fast" else 0.65
        compression_ratio_threshold = 1.8
        min_chunk_s = 0.8
        min_speech_ms = 400
        vad_parameters: dict[str, float | int] = {
            "min_silence_duration_ms": 500,
            "speech_pad_ms": 120,
            "min_speech_duration_ms": 300,
        }
    else:
        no_speech_threshold = 0.45 if config.profile == "quality" else 0.6
        compression_ratio_threshold = 2.2 if config.profile == "quality" else 2.0
        min_chunk_s = 0.25
        min_speech_ms = 200
        vad_parameters = {
            "min_silence_duration_ms": 400,
            "speech_pad_ms": 200,
            "min_speech_duration_ms": 150,
        }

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
        model=model,
        min_chunk_s=min_chunk_s,
        min_speech_ms=min_speech_ms,
        vad_parameters=vad_parameters,
        temperature=temperature,
    )
