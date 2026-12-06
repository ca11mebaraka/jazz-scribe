"""GigaAM engine (optional extra; ADR-0002 RU-first when installed)."""

from __future__ import annotations

import os

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.cpuinfo import physical_cpu_count
from jazz_scribe.segmenter import AudioSegment


def _apply_cpu_thread_cap(n: int) -> int:
    """Cap torch/OpenMP threads for weak-CPU live (Chromium needs spare cores)."""
    n = max(1, int(n))
    os.environ.setdefault("OMP_NUM_THREADS", str(n))
    os.environ.setdefault("MKL_NUM_THREADS", str(n))
    os.environ.setdefault("OPENBLAS_NUM_THREADS", str(n))
    try:
        import torch

        torch.set_num_threads(n)
    except Exception:  # noqa: BLE001 — torch optional / already initialized
        pass
    return n

# gigaam.model.LONGFORM_THRESHOLD is 400_000 samples @ 16 kHz ≈ 25 s.
# Stay under it with a small margin; official longform needs pyannote (heavy).
_LONGFORM_SAMPLES = 400_000
# Historical portable default (v0.1.21): 20 s windows, no overlap.
_DEFAULT_CHUNK_S = 20.0
_DEFAULT_OVERLAP_S = 0.0
# Samples @ 16 kHz for the default 20 s window (tests / docs still import this).
_CHUNK_SAMPLES = int(_DEFAULT_CHUNK_S * 16_000)


def stitch_chunk_texts(parts: list[str], *, max_overlap_words: int = 12) -> str:
    """Join chunk transcripts; drop duplicated overlap word prefixes/suffixes."""
    cleaned = [p.strip() for p in parts if p and str(p).strip()]
    if not cleaned:
        return ""
    out = cleaned[0]
    for nxt in cleaned[1:]:
        out = _merge_overlap_text(out, nxt, max_overlap_words=max_overlap_words)
    return out.strip()


def _merge_overlap_text(left: str, right: str, *, max_overlap_words: int = 12) -> str:
    lw = left.split()
    rw = right.split()
    if not lw:
        return right
    if not rw:
        return left
    max_k = min(int(max_overlap_words), len(lw), len(rw))
    for k in range(max_k, 0, -1):
        if [w.casefold() for w in lw[-k:]] == [w.casefold() for w in rw[:k]]:
            return " ".join(lw + rw[k:])
    return " ".join(lw + rw)


class GigaAMEngine:
    name = "gigaam"
    # Class defaults so tests that construct via ``__new__`` still chunk.
    _chunk_s: float = _DEFAULT_CHUNK_S
    _overlap_s: float = _DEFAULT_OVERLAP_S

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
        # Match Whisper: physical cores, not SMT; leave headroom for bridge/Chromium.
        env_threads = (os.environ.get("JAZZ_ASR_CPU_THREADS") or "").strip()
        if env_threads.isdigit() and int(env_threads) > 0:
            self.cpu_threads = _apply_cpu_thread_cap(int(env_threads))
        else:
            phys = max(1, int(physical_cpu_count()))
            # On 2-core laptops keep 1–2; on 4+ leave one logical spare via phys count.
            self.cpu_threads = _apply_cpu_thread_cap(phys)
        # Public API varies by gigaam version; keep load best-effort.
        self._model = gigaam.load_model(self.model)
        self._chunk_s = float(
            config.gigaam_chunk_s if config.gigaam_chunk_s is not None else _DEFAULT_CHUNK_S
        )
        self._overlap_s = float(
            config.gigaam_chunk_overlap_s
            if config.gigaam_chunk_overlap_s is not None
            else _DEFAULT_OVERLAP_S
        )
        if self._chunk_s <= 0:
            raise ValueError(f"gigaam_chunk_s must be > 0, got {self._chunk_s}")
        if self._overlap_s < 0:
            raise ValueError(f"gigaam_chunk_overlap_s must be >= 0, got {self._overlap_s}")
        if self._overlap_s >= self._chunk_s:
            raise ValueError(
                f"gigaam_chunk_overlap_s ({self._overlap_s}) must be < "
                f"gigaam_chunk_s ({self._chunk_s})"
            )

    def transcribe(self, segment: AudioSegment) -> str:
        from jazz_scribe.asr.postprocess import boost_quiet_pcm16

        # Soft preamp for near-silent clips (SOVA empty_hyp); no-op above threshold.
        pcm = boost_quiet_pcm16(segment.pcm16_le)
        rate = segment.sample_rate
        n_samples = len(pcm) // 2
        if n_samples <= _LONGFORM_SAMPLES:
            return self._transcribe_wav_bytes(pcm, rate)

        # Portable long-audio path: fixed chunks (no pyannote dependency).
        # Stitch with overlap dedupe; empty chunk results are skipped.
        # gigaam.transcribe rejects windows >~25 s — clamp so chunk_s=30 does not crash.
        chunk_samples = max(1, int(self._chunk_s * rate))
        chunk_samples = min(chunk_samples, _LONGFORM_SAMPLES)
        overlap_samples = max(0, int(self._overlap_s * rate))
        if overlap_samples >= chunk_samples:
            overlap_samples = max(0, chunk_samples // 5)
        step_samples = max(1, chunk_samples - overlap_samples)
        parts: list[str] = []
        start = 0
        while start < n_samples:
            end = min(n_samples, start + chunk_samples)
            # bytes: 2 per sample
            chunk = pcm[start * 2 : end * 2]
            if len(chunk) < rate:  # <0.5 s of int16 mono
                break
            text = self._transcribe_wav_bytes(bytes(chunk), rate)
            if text:
                parts.append(text)
            if end >= n_samples:
                break
            start += step_samples
        return stitch_chunk_texts(parts)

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
