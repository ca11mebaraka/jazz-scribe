"""Build ASR engines with VAD gating."""

from __future__ import annotations

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.config import AsrConfig, resolve_decode_options
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.vad import EnergyVad, SileroVad, build_vad


class GatedAsrEngine:
    """Wrap any engine with VAD; silence yields empty string (no transcript line).

    Always resamples to 16 kHz and soft-normalizes before VAD/ASR — missing
    48→16 resample was a live WER cliff when the browser AudioContext ran at
    hardware rate.
    """

    def __init__(self, inner: AsrEngine, vad: EnergyVad | SileroVad) -> None:
        self._inner = inner
        self._vad = vad
        self.name = inner.name
        self.model = inner.model
        self.cpu_threads = getattr(inner, "cpu_threads", None)

    @property
    def last_engine_name(self) -> str | None:
        return getattr(self._inner, "last_engine_name", None)

    @property
    def last_language(self) -> str | None:
        return getattr(self._inner, "last_language", None)

    def set_participant_language(self, participant_id: str, language: str) -> None:
        setter = getattr(self._inner, "set_participant_language", None)
        if callable(setter):
            setter(participant_id, language)

    def set_profile(self, profile: str) -> None:
        setter = getattr(self._inner, "set_profile", None)
        if callable(setter):
            setter(profile)
        self.model = self._inner.model
        self.cpu_threads = getattr(self._inner, "cpu_threads", self.cpu_threads)

    def transcribe(self, segment: AudioSegment) -> str:
        from jazz_scribe.asr.postprocess import boost_quiet_pcm16
        from jazz_scribe.audio_path import prepare_pcm_for_asr

        channels = int(getattr(segment, "channels", 1) or 1)
        pcm, rate = prepare_pcm_for_asr(segment.pcm16_le, segment.sample_rate, channels=channels)
        # Soft preamp after prep, before VAD: peak_normalize leaves peak<0.02
        # alone, so near-silent speech (RMS≲0.01) would still be gated out —
        # GigaAM recovers it after a gentle gain.
        pcm = boost_quiet_pcm16(pcm)
        prepared = AudioSegment(
            participant_id=segment.participant_id,
            seq_start=segment.seq_start,
            seq_end=segment.seq_end,
            sample_rate=rate,
            pcm16_le=pcm,
        )
        if not self._vad.is_speech(prepared.pcm16_le, prepared.sample_rate):
            return ""
        text = self._inner.transcribe(prepared)
        # Keep model / name in sync when the inner router switches engines.
        self.model = getattr(self._inner, "model", self.model)
        routed = getattr(self._inner, "last_engine_name", None)
        if isinstance(routed, str) and routed:
            self.name = routed
        return text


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
        gigaam_chunk_s=cfg.gigaam_chunk_s,
        gigaam_chunk_overlap_s=cfg.gigaam_chunk_overlap_s,
        gigaam_chunk_pause_snap_s=cfg.gigaam_chunk_pause_snap_s,
        beam_size=cfg.beam_size,
        temperature=cfg.temperature,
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


def _is_mixed_language(language: str | None) -> bool:
    lang = (language or "").strip().lower()
    return lang in {"mixed", "ru+en", "en+ru", "auto-mixed", "bilingual"}


def build_language_router(
    config: AsrConfig | None = None,
    *,
    language_by_participant: dict[str, str] | None = None,
    prefer_mock: bool = False,
) -> AsrEngine:
    """Build RU+EN router (GigaAM/mock for RU, Whisper/mock for EN)."""
    import os

    from jazz_scribe.asr.language_router import LanguageRoutingAsrEngine

    cfg = config or AsrConfig()
    force_mock = prefer_mock or os.environ.get("JAZZ_ASR_ROUTER_MOCK", "").strip() in {
        "1",
        "true",
        "yes",
    }
    if force_mock:
        ru: AsrEngine = MockAsrEngine()
        en: AsrEngine = MockAsrEngine()
    else:
        ru = _try_gigaam(_cfg_copy(cfg, engine="gigaam")) or MockAsrEngine()
        en_cfg = _cfg_copy(cfg, engine="faster_whisper")
        # Prefer Whisper for Latin/EN side; fall back to mock when extras missing.
        en = _try_faster_whisper(en_cfg) or MockAsrEngine()
    # Tag mock engines so events show which side routed.
    if getattr(ru, "name", None) == "mock":
        ru.name = "mock-ru"  # type: ignore[attr-defined]
    if getattr(en, "name", None) == "mock":
        en.name = "mock-en"  # type: ignore[attr-defined]
    return LanguageRoutingAsrEngine(
        ru_engine=ru,
        en_engine=en,
        language_by_participant=language_by_participant,
        default_language="ru",
    )


def build_asr_engine(config: AsrConfig | None = None) -> AsrEngine:
    cfg = config or AsrConfig()
    engine = cfg.engine.lower()
    if engine in {"none", "record", "record_only"}:
        from jazz_scribe.asr.record_only import RecordOnlyAsrEngine

        # No VAD gate: record-only must never drop PCM via silence gate.
        return RecordOnlyAsrEngine()
    if engine == "mock":
        inner: AsrEngine = MockAsrEngine()
    elif engine == "faster_whisper":
        from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

        inner = FasterWhisperEngine(cfg)
    elif engine == "gigaam":
        from jazz_scribe.asr.gigaam_engine import GigaAMEngine

        inner = GigaAMEngine(cfg)
    elif engine in {"language_router", "mixed"} or (
        engine == "auto" and _is_mixed_language(cfg.language)
    ):
        # Mixed RU+EN: route per participant (simulation / bilingual meetings).
        inner = build_language_router(cfg)
        decode = resolve_decode_options(_cfg_copy(cfg, engine="faster_whisper"))
        vad = build_vad(cfg.vad, min_speech_ms=decode.min_speech_ms)
        return GatedAsrEngine(inner, vad)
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
