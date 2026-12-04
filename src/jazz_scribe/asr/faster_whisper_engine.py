"""faster-whisper CPU engine (optional extra)."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_model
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
        self._whisper = WhisperModel(
            self.model,
            device=config.device,
            compute_type=config.compute_type,
        )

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
        segments, _info = self._whisper.transcribe(
            buf,
            language=self._language,
            vad_filter=True,
            beam_size=1,
            condition_on_previous_text=False,
        )
        parts = [s.text.strip() for s in segments if s.text and s.text.strip()]
        return " ".join(parts).strip()
