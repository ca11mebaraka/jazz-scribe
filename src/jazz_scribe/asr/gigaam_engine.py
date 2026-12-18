"""GigaAM engine (optional extra; ADR-0002 RU-first when installed)."""

from __future__ import annotations

import array
import math
import os
import re
import threading
import wave
from collections.abc import Iterator
from contextlib import contextmanager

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
# Portable longform defaults (promoted 2026-12-06 pause-snap hillclimb).
_DEFAULT_CHUNK_S = 20.0
_DEFAULT_OVERLAP_S = 0.5
_DEFAULT_PAUSE_SNAP_S = 1.0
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


def _overlap_token_key(word: str) -> str:
    """Casefold + strip edge punctuation so «встрече.» matches «встрече»."""
    # Keep letters/digits/hyphen/underscore inside; drop leading/trailing punct.
    core = re.sub(r"^[^\w\-]+|[^\w\-]+$", "", word or "", flags=re.UNICODE)
    return core.casefold()


def _merge_overlap_text(left: str, right: str, *, max_overlap_words: int = 12) -> str:
    lw = left.split()
    rw = right.split()
    if not lw:
        return right
    if not rw:
        return left
    max_k = min(int(max_overlap_words), len(lw), len(rw))
    for k in range(max_k, 0, -1):
        left_slice = lw[-k:]
        right_slice = rw[:k]
        left_keys = [_overlap_token_key(w) for w in left_slice]
        right_keys = [_overlap_token_key(w) for w in right_slice]
        # Punct-only tokens fold to ""; keep exact casefold match for those windows
        # so «два три .» still dedupes, while «встрече.»↔«встрече» still merges.
        if any(not key for key in (*left_keys, *right_keys)):
            if [w.casefold() for w in left_slice] == [w.casefold() for w in right_slice]:
                return " ".join(lw + rw[k:])
            continue
        if left_keys == right_keys:
            return " ".join(lw + rw[k:])
    return " ".join(lw + rw)


def _frame_rms(pcm: bytes, rate: int, *, frame_ms: float = 30.0) -> list[float]:
    """Per-frame RMS over int16 mono PCM (for pause snapping)."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    frame = max(1, int(rate * frame_ms / 1000.0))
    out: list[float] = []
    for i in range(0, len(samples), frame):
        chunk = samples[i : i + frame]
        if not chunk:
            continue
        acc = sum((s / 32768.0) ** 2 for s in chunk)
        out.append(math.sqrt(acc / len(chunk)))
    return out


def find_pause_cut_sample(
    pcm: bytes,
    rate: int,
    *,
    target: int,
    search_radius_s: float,
    frame_ms: float = 30.0,
    min_start: int = 0,
    max_end: int | None = None,
) -> int:
    """Snap ``target`` to the quietest frame within ±``search_radius_s``.

    Ties break toward the nominal target. Returns a sample index in
    ``[min_start, max_end]`` (inclusive start / exclusive-friendly end).
    """
    n = len(pcm) // 2
    hi_lim = n if max_end is None else min(n, max_end)
    lo_lim = max(0, min_start)
    target = max(lo_lim, min(hi_lim, int(target)))
    if search_radius_s <= 0 or hi_lim <= lo_lim or n == 0:
        return target
    frame = max(1, int(rate * frame_ms / 1000.0))
    radius = max(frame, int(search_radius_s * rate))
    lo = max(lo_lim, target - radius)
    hi = min(hi_lim, target + radius)
    if hi <= lo:
        return target
    # Restrict PCM view to the search window for RMS.
    window = pcm[lo * 2 : hi * 2]
    rms = _frame_rms(window, rate, frame_ms=frame_ms)
    if not rms:
        return target
    best_idx = 0
    best_key: tuple[float, int] | None = None
    for fi, val in enumerate(rms):
        center = lo + fi * frame + frame // 2
        if center < lo_lim or center > hi_lim:
            continue
        key = (val, abs(center - target))
        if best_key is None or key < best_key:
            best_key = key
            best_idx = center
    return max(lo_lim, min(hi_lim, best_idx))


def plan_longform_windows(
    n_samples: int,
    rate: int,
    *,
    chunk_s: float,
    overlap_s: float,
    pause_snap_s: float = 0.0,
    pcm: bytes | None = None,
    max_chunk_samples: int = _LONGFORM_SAMPLES,
    min_chunk_s: float = 5.0,
) -> list[tuple[int, int]]:
    """Plan (start, end) sample windows for portable longform chunking.

    When ``pause_snap_s > 0`` and ``pcm`` is provided, each nominal cut is
    moved to a nearby low-energy frame (still ≤ ``max_chunk_samples``).
    """
    chunk_samples = max(1, min(int(chunk_s * rate), max_chunk_samples))
    overlap_samples = max(0, int(overlap_s * rate))
    if overlap_samples >= chunk_samples:
        overlap_samples = max(0, chunk_samples // 5)
    min_chunk = max(1, int(min_chunk_s * rate))
    windows: list[tuple[int, int]] = []
    start = 0
    while start < n_samples:
        max_end = min(n_samples, start + max_chunk_samples)
        ideal_end = min(n_samples, start + chunk_samples)
        if pause_snap_s > 0 and pcm is not None and ideal_end < n_samples:
            end = find_pause_cut_sample(
                pcm,
                rate,
                target=ideal_end,
                search_radius_s=pause_snap_s,
                min_start=start + min_chunk,
                max_end=max_end,
            )
        else:
            end = ideal_end
        end = max(start + 1, min(max_end, end))
        # Drop tiny tails (<0.5 s) at EOF.
        if end - start < rate // 2 and end >= n_samples:
            break
        windows.append((start, end))
        if end >= n_samples:
            break
        step = max(1, end - start - overlap_samples)
        nxt = start + step
        if nxt <= start:
            nxt = end
        start = nxt
    return windows


# gigaam 0.1.0 preprocess.load_audio shells out to ffmpeg (s16le @ 16 kHz).
# Portable Windows has no ffmpeg/sox, so subprocess raises WinError 2
# (FileNotFoundError) even though the chunk wav is already on disk.
_GIGAAM_SAMPLE_RATE = 16_000
_loader_lock = threading.Lock()
_loader_depth = 0
_loader_saved: list[tuple[object, object]] | None = None


def _read_wav_wave(path: str) -> tuple[bytes, int]:
    """Mono PCM16 via stdlib ``wave``. Raises if the file is not PCM16."""
    with wave.open(path, "rb") as wf:
        channels = int(wf.getnchannels())
        width = int(wf.getsampwidth())
        rate = int(wf.getframerate())
        raw = wf.readframes(wf.getnframes())
    if rate <= 0:
        raise wave.Error(f"bad sample rate {rate}")
    if width != 2:
        raise wave.Error(f"sampwidth {width} is not PCM16")
    if channels < 1:
        raise wave.Error("wav has no channels")
    if channels == 1:
        return raw, rate
    from jazz_scribe.audio_path import stereo_to_mono_pcm16

    return stereo_to_mono_pcm16(raw, channels=channels), rate


def _read_wav_soundfile(path: str) -> tuple[bytes, int]:
    """Optional soundfile fallback. No new binary: import only if present."""
    try:
        import soundfile as sf
    except ImportError as exc:
        raise OSError(
            f"cannot read '{path}' as PCM16 wav "
            "(stdlib wave failed and soundfile is not installed)"
        ) from exc
    try:
        data, rate = sf.read(path, dtype="int16", always_2d=True)
    except Exception as exc:  # noqa: BLE001 — surface as the ASR OSError path
        raise OSError(f"soundfile failed to read '{path}': {exc}") from exc
    if int(rate) <= 0:
        raise OSError(f"bad sample rate in '{path}'")
    channels = int(data.shape[1]) if getattr(data, "ndim", 1) == 2 else 1
    flat = data.reshape(-1)
    pcm = flat.tobytes()
    if channels > 1:
        from jazz_scribe.audio_path import stereo_to_mono_pcm16

        pcm = stereo_to_mono_pcm16(pcm, channels=channels)
    return pcm, int(rate)


def read_wav_pcm16_mono(path: str) -> tuple[bytes, int]:
    """Read a wav to mono PCM16 without ffmpeg or sox.

    Prefers the stdlib ``wave`` module (always in the portable zip). Falls
    back to ``soundfile`` only when that module is already installed.
    """
    try:
        return _read_wav_wave(path)
    except FileNotFoundError:
        raise
    except (wave.Error, EOFError, OSError, ValueError):
        return _read_wav_soundfile(path)


def _pcm16_to_gigaam_tensor(pcm16_le: bytes, *, return_format: str):
    """Match ``gigaam.preprocess.load_audio``: int16, or float32 / 32768."""
    import torch

    buf = pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)]
    if not buf:
        empty = torch.empty(0, dtype=torch.int16)
        if return_format == "float":
            return empty.to(dtype=torch.float32)
        return empty
    samples = array.array("h")
    samples.frombytes(buf)
    tensor = torch.tensor(samples, dtype=torch.int16)
    if return_format == "float":
        return tensor.to(dtype=torch.float32) / 32768.0
    return tensor


def load_wav_for_gigaam(
    audio_path: str,
    sample_rate: int = _GIGAAM_SAMPLE_RATE,
    return_format: str = "float",
):
    """Drop-in for ``gigaam.preprocess.load_audio`` that never spawns ffmpeg."""
    pcm, rate = read_wav_pcm16_mono(str(audio_path))
    target = int(sample_rate)
    if rate != target:
        from jazz_scribe.audio_path import resample_pcm16

        pcm = resample_pcm16(pcm, rate, target)
    return _pcm16_to_gigaam_tensor(pcm, return_format=return_format)


def _gigaam_audio_modules() -> list[object]:
    """Modules that bound ``load_audio`` by ``from .preprocess import``."""
    mods: list[object] = []
    try:
        import gigaam.model as model_mod
    except ImportError:
        return mods
    mods.append(model_mod)
    try:
        import gigaam.preprocess as pre_mod
    except ImportError:
        pre_mod = None
    if pre_mod is not None:
        mods.append(pre_mod)
    try:
        import gigaam as gigaam_pkg
    except ImportError:
        gigaam_pkg = None
    if gigaam_pkg is not None and hasattr(gigaam_pkg, "load_audio"):
        mods.append(gigaam_pkg)
    return mods


def _swap_load_audio(modules: list[object]) -> list[tuple[object, object]]:
    saved: list[tuple[object, object]] = []
    for mod in modules:
        current = getattr(mod, "load_audio", None)
        if current is None:
            continue
        saved.append((mod, current))
        if current is not load_wav_for_gigaam:
            mod.load_audio = load_wav_for_gigaam  # type: ignore[attr-defined]
    return saved


def _restore_load_audio(saved: list[tuple[object, object]]) -> None:
    for mod, fn in saved:
        mod.load_audio = fn  # type: ignore[attr-defined]


@contextmanager
def _gigaam_wav_loader() -> Iterator[None]:
    """Point gigaam's ``load_audio`` at :func:`load_wav_for_gigaam`.

    Refcounted so overlapping ASR workers do not restore ffmpeg mid-call.
    """
    global _loader_depth, _loader_saved
    with _loader_lock:
        if _loader_depth == 0:
            _loader_saved = _swap_load_audio(_gigaam_audio_modules())
        _loader_depth += 1
    try:
        yield
    finally:
        with _loader_lock:
            _loader_depth -= 1
            if _loader_depth == 0 and _loader_saved is not None:
                _restore_load_audio(_loader_saved)
                _loader_saved = None


class GigaAMEngine:
    name = "gigaam"
    # Class defaults so tests that construct via ``__new__`` still chunk.
    _chunk_s: float = _DEFAULT_CHUNK_S
    _overlap_s: float = _DEFAULT_OVERLAP_S
    _pause_snap_s: float = _DEFAULT_PAUSE_SNAP_S

    def __init__(self, config: AsrConfig) -> None:
        try:
            import gigaam  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "gigaam is not installed. Install with: "
                'pip install "jazz-scribe[asr-gigaam]" '
                "(or use engine=faster_whisper / mock)."
            ) from exc
        self._gigaam = gigaam
        self._config = config
        # Match Whisper: physical cores, not SMT; leave headroom for bridge/Chromium.
        env_threads = (os.environ.get("JAZZ_ASR_CPU_THREADS") or "").strip()
        if env_threads.isdigit() and int(env_threads) > 0:
            self.cpu_threads = _apply_cpu_thread_cap(int(env_threads))
        else:
            phys = max(1, int(physical_cpu_count()))
            # On 2-core laptops keep 1–2; on 4+ leave one logical spare via phys count.
            self.cpu_threads = _apply_cpu_thread_cap(phys)
        self._chunk_s = float(
            config.gigaam_chunk_s if config.gigaam_chunk_s is not None else _DEFAULT_CHUNK_S
        )
        self._overlap_s = float(
            config.gigaam_chunk_overlap_s
            if config.gigaam_chunk_overlap_s is not None
            else _DEFAULT_OVERLAP_S
        )
        self._pause_snap_s = float(
            config.gigaam_chunk_pause_snap_s
            if config.gigaam_chunk_pause_snap_s is not None
            else _DEFAULT_PAUSE_SNAP_S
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
        if self._pause_snap_s < 0:
            raise ValueError(
                f"gigaam_chunk_pause_snap_s must be >= 0, got {self._pause_snap_s}"
            )
        self._load_for_profile(config.profile, model_override=config.model)

    def _load_for_profile(self, profile: str, *, model_override: str | None = None) -> None:
        """Load GigaAM weights for ``profile`` (v2 family only: rnnt ↔ ctc).

        PyPI ``gigaam==0.1.0`` exposes no decode knobs on ``transcribe(wav)`` /
        ``load_model`` beyond ``model_name`` (greedy CTC/RNNT only). The real
        speed lever for ``fast`` is therefore ``PROFILE_MODELS`` → ``v2_ctc``
        vs ``v2_rnnt`` — still GigaAM v2, not v3/v4.
        """
        cfg = AsrConfig(
            engine="gigaam",
            profile=profile,
            model=model_override,
            device=self._config.device,
            compute_type=self._config.compute_type,
            vad=self._config.vad,
            language=self._config.language,
            glossary=self._config.glossary,
            initial_prompt=self._config.initial_prompt,
            low_memory=self._config.low_memory,
            gigaam_chunk_s=self._chunk_s,
            gigaam_chunk_overlap_s=self._overlap_s,
            gigaam_chunk_pause_snap_s=self._pause_snap_s,
        )
        chosen = resolve_model(cfg)
        previous = getattr(self, "_model", None)
        previous_id = getattr(self, "model", None)
        # balanced↔quality both map to v2_rnnt — only retag profile, no reload.
        if previous is not None and previous_id == chosen:
            self._profile = profile
            self.model = chosen
            return
        print(
            f"jazz-scribe: loading GigaAM model {chosen!r} "
            f"(profile={profile}, cpu_threads={self.cpu_threads})...",
            flush=True,
        )
        # Keep previous weights until the new load succeeds (failed switch must
        # not brick the session with _model=None + a stuck profile name).
        loaded = self._gigaam.load_model(chosen)
        self._model = loaded
        self.model = chosen
        self._profile = profile
        if previous is not None and previous is not loaded:
            try:
                del previous
            except Exception as exc:  # noqa: BLE001 — best-effort model swap
                import logging

                logging.getLogger("jazz_scribe.asr").debug(
                    "gigaam previous model release failed: %s: %s",
                    type(exc).__name__,
                    exc,
                )
            import gc

            gc.collect()
        print(
            f"jazz-scribe: GigaAM model {chosen!r} ready "
            f"(profile={profile}, cpu_threads={self.cpu_threads})",
            flush=True,
        )

    def set_profile(self, profile: str) -> None:
        """Reload GigaAM v2 weights when the speed profile changes.

        ``balanced``/``quality`` → ``v2_rnnt``; ``fast`` → ``v2_ctc``. There is
        no beam/temperature API in gigaam 0.1.0 — only model id.
        """
        if profile == getattr(self, "_profile", None):
            return
        # Explicit --asr-model wins until cleared; profile switch implies profile models.
        self._load_for_profile(profile, model_override=None)

    def transcribe(self, segment: AudioSegment) -> str:
        from jazz_scribe.asr.postprocess import boost_quiet_pcm16

        # Soft preamp for near-silent clips (SOVA empty_hyp); no-op above threshold.
        pcm = boost_quiet_pcm16(segment.pcm16_le)
        rate = segment.sample_rate
        n_samples = len(pcm) // 2
        if n_samples <= _LONGFORM_SAMPLES:
            return self._transcribe_wav_bytes(pcm, rate)

        # Portable long-audio path: planned windows (optional pause snap + overlap).
        # Stitch with overlap dedupe; empty chunk results are skipped.
        # gigaam.transcribe rejects windows >~25 s — plan_longform_windows clamps.
        windows = plan_longform_windows(
            n_samples,
            rate,
            chunk_s=self._chunk_s,
            overlap_s=self._overlap_s,
            pause_snap_s=self._pause_snap_s,
            pcm=pcm if self._pause_snap_s > 0 else None,
        )
        parts: list[str] = []
        for start, end in windows:
            chunk = pcm[start * 2 : end * 2]
            if len(chunk) < rate:  # <0.5 s of int16 mono
                continue
            text = self._transcribe_wav_bytes(bytes(chunk), rate)
            if text:
                parts.append(text)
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
                # gigaam.transcribe → load_audio spawns ffmpeg. Portable zip has
                # neither ffmpeg nor sox (WinError 2). Read the wav we just wrote
                # with stdlib wave / optional soundfile instead.
                with _gigaam_wav_loader():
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
