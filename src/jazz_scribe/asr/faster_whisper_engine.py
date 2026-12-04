"""faster-whisper CPU engine (optional extra)."""

from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.asr.config import AsrConfig, resolve_model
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
        self._language = config.language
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
            language=self._language,
            vad_filter=True,
            beam_size=1,
            condition_on_previous_text=False,
        )
        parts = [s.text.strip() for s in segments if s.text and s.text.strip()]
        return " ".join(parts).strip()
