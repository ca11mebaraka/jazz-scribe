"""Build ASR engines with VAD gating."""

from __future__ import annotations

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.config import AsrConfig, resolve_decode_options
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.vad import EnergyVad, SileroVad, build_vad


class GatedAsrEngine:
    """Wrap any engine with VAD; silence yields empty string (no transcript line)."""

    def __init__(self, inner: AsrEngine, vad: EnergyVad | SileroVad) -> None:
        self._inner = inner
        self._vad = vad
        self.name = inner.name
        self.model = inner.model
        self.cpu_threads = getattr(inner, "cpu_threads", None)

    def set_profile(self, profile: str) -> None:
        setter = getattr(self._inner, "set_profile", None)
        if callable(setter):
            setter(profile)
        self.model = self._inner.model
        self.cpu_threads = getattr(self._inner, "cpu_threads", self.cpu_threads)

    def transcribe(self, segment: AudioSegment) -> str:
        if not self._vad.is_speech(segment.pcm16_le, segment.sample_rate):
            return ""
        return self._inner.transcribe(segment)


def _is_ru_language(language: str | None) -> bool:
    lang = (language or "ru").strip().lower()
    return lang == "ru" or lang.startswith("ru-") or lang.startswith("ru_")


def _cfg_copy(cfg: AsrConfig, *, engine: str) -> AsrConfig:
    return AsrConfig(
        engine=engine,
        profile=cfg.profile,
        model=cfg.model,
        device=cfg.device,
        compute_type=cfg.compute_type,
        vad=cfg.vad,
        language=cfg.language,
        glossary=cfg.glossary,
        initial_prompt=cfg.initial_prompt,
        low_memory=cfg.low_memory,
        polish=cfg.polish,
        polish_numbers=cfg.polish_numbers,
        polish_glossary=cfg.polish_glossary,
        polish_glossary_path=cfg.polish_glossary_path,
    )


def _try_gigaam(cfg: AsrConfig) -> AsrEngine | None:
    try:
        from jazz_scribe.asr.gigaam_engine import GigaAMEngine

        return GigaAMEngine(_cfg_copy(cfg, engine="gigaam"))
    except ImportError:
        return None


def _try_faster_whisper(cfg: AsrConfig) -> AsrEngine | None:
    try:
        from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

        return FasterWhisperEngine(_cfg_copy(cfg, engine="faster_whisper"))
    except ImportError:
        return None


def build_asr_engine(config: AsrConfig | None = None) -> AsrEngine:
    cfg = config or AsrConfig()
    engine = cfg.engine.lower()
    if engine == "mock":
        inner: AsrEngine = MockAsrEngine()
    elif engine == "faster_whisper":
        from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

        inner = FasterWhisperEngine(cfg)
    elif engine == "gigaam":
        from jazz_scribe.asr.gigaam_engine import GigaAMEngine

        inner = GigaAMEngine(cfg)
    elif engine == "auto":
        # RU (default product language): GigaAM when installed, else Whisper, else mock.
        # EN / mixed / other: Whisper first (code-switch + Latin script), GigaAM fallback.
        if _is_ru_language(cfg.language):
            order = (_try_gigaam, _try_faster_whisper)
        else:
            order = (_try_faster_whisper, _try_gigaam)
        picked: AsrEngine | None = None
        for factory in order:
            picked = factory(cfg)
            if picked is not None:
                break
        inner = picked if picked is not None else MockAsrEngine()
    else:
        raise ValueError(f"unknown asr engine: {cfg.engine}")
    # VAD min_speech follows the engine that actually loaded (auto may fall back).
    effective = inner.name if inner.name in {"gigaam", "faster_whisper"} else cfg.engine
    decode = resolve_decode_options(_cfg_copy(cfg, engine=effective))
    vad = build_vad(cfg.vad, min_speech_ms=decode.min_speech_ms)
    return GatedAsrEngine(inner, vad)
