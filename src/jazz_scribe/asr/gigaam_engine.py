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
        import os
        import tempfile
        import wave

        # Current gigaam builds expect a filesystem path (ffmpeg load_audio), not BytesIO.
        fd, path = tempfile.mkstemp(prefix="jazz-scribe-gigaam-", suffix=".wav")
        try:
            os.close(fd)
            with wave.open(path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(segment.sample_rate)
                wf.writeframes(segment.pcm16_le)
            text = self._model.transcribe(path)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        if isinstance(text, dict):
            return str(text.get("text") or "").strip()
        return str(text or "").strip()
