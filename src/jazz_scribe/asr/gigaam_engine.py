"""GigaAM engine (optional extra; ADR-0002 RU-first when installed)."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.segmenter import AudioSegment

# gigaam.model.LONGFORM_THRESHOLD is 400_000 samples @ 16 kHz ≈ 25 s.
# Stay under it with a small margin; official longform needs pyannote (heavy).
_LONGFORM_SAMPLES = 400_000
_CHUNK_SAMPLES = 320_000  # 20 s @ 16 kHz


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

        pcm = segment.pcm16_le
        rate = segment.sample_rate
        n_samples = len(pcm) // 2
        if n_samples <= _LONGFORM_SAMPLES:
            return self._transcribe_wav_bytes(pcm, rate)

        # Portable long-audio path: fixed chunks (no pyannote dependency).
        # Stitch with single spaces; empty chunk results are skipped.
        parts: list[str] = []
        step = _CHUNK_SAMPLES * 2  # bytes
        for start in range(0, len(pcm), step):
            chunk = pcm[start : start + step]
            if len(chunk) < rate:  # <0.5 s of int16 mono
                continue
            text = self._transcribe_wav_bytes(bytes(chunk), rate)
            if text:
                parts.append(text)
        return " ".join(parts).strip()

    def _transcribe_wav_bytes(self, pcm16_le: bytes, sample_rate: int) -> str:
        import os
        import tempfile
        import wave

        from jazz_scribe.asr.runtime_memory import release_asr_caches

        # Own the buffer so wave/gigaam never see a read-only memoryview.
        pcm16_le = bytes(pcm16_le)
        fd, path = tempfile.mkstemp(prefix="jazz-scribe-gigaam-", suffix=".wav")
        text = ""
        try:
            os.close(fd)
            try:
                with wave.open(path, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(pcm16_le)
            except OSError as exc:
                # ENOSPC / permission — surface as ASR error; pipeline stays alive.
                raise OSError(f"gigaam wav write failed ({path}): {exc}") from exc
            try:
                text = self._model.transcribe(path)
            except OSError as exc:
                raise OSError(f"gigaam wav read/transcribe failed ({path}): {exc}") from exc
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
            # Drop PCM copy + torch scratch so multi-hour RSS plateaus.
            del pcm16_le
            release_asr_caches(trim_heap=False)
        if isinstance(text, dict):
            return str(text.get("text") or "").strip()
        return str(text or "").strip()
