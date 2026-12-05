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


def build_asr_engine(config: AsrConfig | None = None) -> AsrEngine:
    cfg = config or AsrConfig()
    decode = resolve_decode_options(cfg)
    vad = build_vad(cfg.vad, min_speech_ms=decode.min_speech_ms)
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
        # Customer default: faster-whisper (turbo profiles); GigaAM optional plugin; else mock.
        try:
            from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

            inner = FasterWhisperEngine(
                AsrConfig(
                    engine="faster_whisper",
                    profile=cfg.profile,
                    vad=cfg.vad,
                    language=cfg.language,
                    glossary=cfg.glossary,
                    initial_prompt=cfg.initial_prompt,
                    low_memory=cfg.low_memory,
                    model=cfg.model,
                )
            )
        except ImportError:
            try:
                from jazz_scribe.asr.gigaam_engine import GigaAMEngine

                inner = GigaAMEngine(
                    AsrConfig(
                        engine="gigaam",
                        profile=cfg.profile,
                        vad=cfg.vad,
                        language=cfg.language,
                        glossary=cfg.glossary,
                        initial_prompt=cfg.initial_prompt,
                        low_memory=cfg.low_memory,
                        model=cfg.model,
                    )
                )
            except ImportError:
                inner = MockAsrEngine()
    else:
        raise ValueError(f"unknown asr engine: {cfg.engine}")
    return GatedAsrEngine(inner, vad)
