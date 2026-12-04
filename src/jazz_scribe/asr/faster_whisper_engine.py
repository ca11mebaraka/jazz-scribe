"""faster-whisper CPU engine (optional extra)."""

from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.asr.config import AsrConfig, resolve_decode_options, resolve_model
from jazz_scribe.asr.postprocess import clean_asr_text
from jazz_scribe.paths import faster_whisper_download_root
from jazz_scribe.segmenter import AudioSegment


class FasterWhisperEngine:
    name = "faster_whisper"

    def __init__(self, config: AsrConfig) -> None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "faster-whisper is not installed. Install with: "
                'pip install "jazz-scribe[asr-whisper]"'
            ) from exc
        self.model = resolve_model(config)
        self._profile = config.profile
        self._decode = resolve_decode_options(config)
        download_root = os.environ.get("JAZZ_WHISPER_DOWNLOAD_ROOT")
        root = (
            Path(download_root).expanduser()
            if download_root
            else faster_whisper_download_root()
        )
        root.mkdir(parents=True, exist_ok=True)
        self.download_root = str(root)
        self._whisper = WhisperModel(
            self.model,
            device=config.device,
            compute_type=config.compute_type,
            download_root=self.download_root,
        )

    def transcribe(self, segment: AudioSegment) -> str:
        # Pass float32 PCM directly — avoids PyAV decode of in-memory WAV
        # (newer PyAV breaks faster-whisper's decode_audio metadata_errors kw).
        import numpy as np

        pcm = np.frombuffer(segment.pcm16_le, dtype=np.int16)
        if pcm.size == 0:
            return ""
        audio = pcm.astype(np.float32) / 32768.0
        segments, _info = self._whisper.transcribe(
            audio,
            language=self._decode.language,
            vad_filter=self._decode.vad_filter,
            beam_size=self._decode.beam_size,
            no_speech_threshold=self._decode.no_speech_threshold,
            compression_ratio_threshold=self._decode.compression_ratio_threshold,
            condition_on_previous_text=self._decode.condition_on_previous_text,
            initial_prompt=self._decode.initial_prompt,
        )
        parts = [s.text.strip() for s in segments if s.text and s.text.strip()]
        text = " ".join(parts).strip()
        duration_s = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
        return clean_asr_text(text, profile=self._profile, segment_duration_s=duration_s)
