"""faster-whisper CPU engine (optional extra)."""

from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.asr.config import (
    AsrConfig,
    resolve_decode_options,
    select_whisper_model,
    warn_high_memory_model,
)
from jazz_scribe.asr.postprocess import clean_asr_text, pcm_rms
from jazz_scribe.asr.whisper_store import apply_hf_token_alias, ensure_whisper_model_dir
from jazz_scribe.cpuinfo import physical_cpu_count
from jazz_scribe.paths import faster_whisper_download_root
from jazz_scribe.segmenter import AudioSegment


class FasterWhisperEngine:
    name = "faster_whisper"

    def __init__(self, config: AsrConfig) -> None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            from jazz_scribe.asr_deps import portable_install_hint

            raise ImportError(portable_install_hint()) from exc

        self._WhisperModel = WhisperModel
        self._config = config
        self.cpu_threads = max(1, int(physical_cpu_count()))
        apply_hf_token_alias()
        self._load_for_profile(config.profile, model_override=config.model)

    def _download_root(self) -> Path:
        download_root = os.environ.get("JAZZ_WHISPER_DOWNLOAD_ROOT")
        root = (
            Path(download_root).expanduser()
            if download_root
            else faster_whisper_download_root()
        )
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _load_for_profile(self, profile: str, *, model_override: str | None = None) -> None:
        cfg = AsrConfig(
            engine="faster_whisper",
            profile=profile,
            model=model_override,
            device=self._config.device,
            compute_type=self._config.compute_type,
            vad=self._config.vad,
            language=self._config.language,
            glossary=self._config.glossary,
            initial_prompt=self._config.initial_prompt,
            low_memory=self._config.low_memory,
        )
        chosen, reason = select_whisper_model(cfg)
        # Rebuild decode options against the *effective* model (after RAM fallback).
        effective = AsrConfig(
            engine="faster_whisper",
            profile=profile,
            model=chosen,
            device=cfg.device,
            compute_type=cfg.compute_type,
            vad=cfg.vad,
            language=cfg.language,
            glossary=cfg.glossary,
            initial_prompt=cfg.initial_prompt,
            low_memory=cfg.low_memory,
        )
        decode = resolve_decode_options(effective)
        warn_high_memory_model(chosen)
        if reason.startswith("ram_fallback") or reason == "low_memory":
            print(
                f"jazz-scribe: ASR model fallback -> {chosen!r} ({reason})",
                file=__import__("sys").stderr,
            )

        root = self._download_root()
        self.download_root = str(root)
        print(
            f"jazz-scribe: preparing Whisper model {chosen!r} under {self.download_root} "
            f"(profile={profile}, cpu_threads={self.cpu_threads})...",
            flush=True,
        )
        model_dir = ensure_whisper_model_dir(chosen, root)
        model_path = str(model_dir)
        print(
            f"jazz-scribe: loading WhisperModel from {model_path}...",
            flush=True,
        )
        # Keep the previous model until the new load succeeds so a failed
        # profile switch does not brick the session (_whisper=None + stuck profile).
        previous = getattr(self, "_whisper", None)
        loaded = self._WhisperModel(
            model_path,
            device=cfg.device,
            compute_type=cfg.compute_type,
            cpu_threads=self.cpu_threads,
            num_workers=1,
        )
        self._whisper = loaded
        self.model = chosen
        self._selection_reason = reason
        self._profile = profile
        self._decode = decode
        self.model_path = model_path
        if previous is not None and previous is not loaded:
            try:
                del previous
            except Exception as exc:  # noqa: BLE001 — best-effort model swap
                import logging

                logging.getLogger("jazz_scribe.asr").debug(
                    "whisper previous model release failed: %s: %s",
                    type(exc).__name__,
                    exc,
                )
            import gc

            gc.collect()
        print(
            f"jazz-scribe: Whisper model {chosen!r} ready "
            f"(profile={profile}, cpu_threads={self.cpu_threads})",
            flush=True,
        )

    def set_profile(self, profile: str) -> None:
        """Reload weights when the speed profile changes (e.g. balanced→fast → small)."""
        if profile == self._profile:
            return
        # Explicit --asr-model wins until cleared; profile switch implies profile models.
        self._load_for_profile(profile, model_override=None)

    def transcribe(self, segment: AudioSegment) -> str:
        # Duration / empty checks must not require numpy (CI [dev] has no ASR extras).
        if not segment.pcm16_le:
            return ""
        duration_s = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
        if duration_s < self._decode.min_chunk_s:
            return ""
        # Pass float32 PCM directly — avoids PyAV decode of in-memory WAV
        # (newer PyAV breaks faster-whisper's decode_audio metadata_errors kw).
        import numpy as np

        pcm = np.frombuffer(segment.pcm16_le, dtype=np.int16)
        if pcm.size == 0:
            return ""
        audio = pcm.astype(np.float32) / 32768.0
        kwargs: dict = {
            "language": self._decode.language,
            "vad_filter": self._decode.vad_filter,
            "beam_size": self._decode.beam_size,
            "temperature": self._decode.temperature,
            "no_speech_threshold": self._decode.no_speech_threshold,
            "compression_ratio_threshold": self._decode.compression_ratio_threshold,
            "condition_on_previous_text": self._decode.condition_on_previous_text,
            "initial_prompt": self._decode.initial_prompt,
        }
        if self._decode.vad_filter and self._decode.vad_parameters:
            kwargs["vad_parameters"] = dict(self._decode.vad_parameters)
        segments, _info = self._whisper.transcribe(audio, **kwargs)
        parts: list[str] = []
        logprobs: list[float] = []
        no_speech: list[float] = []
        for seg in segments:
            text_part = (seg.text or "").strip()
            if not text_part:
                continue
            # Drop individual Whisper segments that look like silence dumps.
            nsp = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
            alp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
            if nsp >= 0.7:
                continue
            if alp <= -1.2 and len(text_part.split()) >= 4:
                continue
            parts.append(text_part)
            no_speech.append(nsp)
            logprobs.append(alp)
        text = " ".join(parts).strip()
        avg_lp = sum(logprobs) / len(logprobs) if logprobs else None
        # Mean (not max): one borderline silence segment must not veto siblings.
        mean_nsp = sum(no_speech) / len(no_speech) if no_speech else None
        return clean_asr_text(
            text,
            profile=self._profile,
            segment_duration_s=duration_s,
            model=self.model,
            pcm_rms_value=pcm_rms(segment.pcm16_le),
            avg_logprob=avg_lp,
            no_speech_prob=mean_nsp,
        )
