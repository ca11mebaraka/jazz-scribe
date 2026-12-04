"""GigaAM-v3 ONNX engine (optional extra; ADR-0002 default when installed)."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.segmenter import AudioSegment


class GigaAMEngine:
    name = "gigaam"

    def __init__(self, config: AsrConfig) -> None:
        try:
            import gigaam  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "gigaam is not installed. Install with: "
                'pip install "jazz-scribe[asr-gigaam]" '
                "(or use engine=faster_whisper / mock)."
            ) from exc
        self.model = resolve_model(config)
        # Public API varies by gigaam version; keep load best-effort.
        self._model = gigaam.load_model(self.model)

    def transcribe(self, segment: AudioSegment) -> str:
        import io
        import wave

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(segment.sample_rate)
            wf.writeframes(segment.pcm16_le)
        buf.seek(0)
        # Prefer file-like / numpy path depending on API.
        try:
            text = self._model.transcribe(buf)
        except TypeError:
            import numpy as np

            pcm = np.frombuffer(segment.pcm16_le, dtype=np.int16).astype(np.float32) / 32768.0
            text = self._model.transcribe(pcm, sample_rate=segment.sample_rate)
        if isinstance(text, dict):
            return str(text.get("text") or "").strip()
        return str(text or "").strip()
