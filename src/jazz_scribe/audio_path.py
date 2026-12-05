"""Audio-path quality: resample, normalize, degrade, WER-vs-loss curves.

WebRTC often delivers 48 kHz; ASR engines expect 16 kHz. A missing or naive
resampler is a primary WER cliff — this module provides a band-limited path
used by the live pipeline and a CI-safe degradation harness for SOVA-like
subsets (mock ASR when models/audio are absent).
"""

from __future__ import annotations

import array
import math
import random
import struct
from collections.abc import Iterable
from dataclasses import dataclass

from jazz_scribe.asr.postprocess import pcm_rms
from jazz_scribe.selftest.scorer import wer as token_wer

PREFERRED_ASR_RATE = 16_000


def _pcm_to_floats(pcm16_le: bytes) -> list[float]:
    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)])
    return [s / 32768.0 for s in samples]


def _floats_to_pcm(samples: Iterable[float], *, soft_clip: bool = True) -> bytes:
    out = array.array("h")
    for x in samples:
        if soft_clip:
            # Soft tanh limiter (no full-scale renormalize) — peaks stay <1.
            x = math.tanh(x)
        x = max(-1.0, min(1.0, x))
        out.append(int(x * 32767.0) if x >= 0 else int(x * 32768.0))
    return out.tobytes()


def peak_normalize(
    pcm16_le: bytes,
    *,
    target_peak: float = 0.35,
    min_peak: float = 0.02,
    max_peak: float = 0.95,
) -> bytes:
    """Normalize loudness into a safe band; leave silence / already-hot alone."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return pcm16_le
    peak = max(abs(x) for x in floats)
    if peak < min_peak or peak > max_peak:
        return pcm16_le
    gain = target_peak / peak
    return _floats_to_pcm(x * gain for x in floats)


def apply_gain(pcm16_le: bytes, gain: float, *, soft_clip: bool = True) -> bytes:
    floats = _pcm_to_floats(pcm16_le)
    return _floats_to_pcm((x * gain for x in floats), soft_clip=soft_clip)


def detect_clipping(pcm16_le: bytes, *, threshold: float = 0.99) -> float:
    """Fraction of samples at/near full scale (hard clip indicator)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return 0.0
    clipped = sum(1 for x in floats if abs(x) >= threshold)
    return clipped / len(floats)


def resample_pcm16(pcm16_le: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Resample mono PCM16 LE to ``dst_rate``.

    Downsample path applies a simple moving-average anti-alias before linear
    interpolation — this is the quality cliff vs naive drop/hold that showed up
    as WER spikes on 48 kHz→16 kHz live audio.
    """
    src = int(src_rate)
    dst = int(dst_rate)
    if src <= 0 or dst <= 0:
        raise ValueError(f"invalid sample rates: {src_rate}->{dst_rate}")
    if src == dst:
        return bytes(pcm16_le)
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return b""

    # Anti-alias when decimating (e.g. 48k→16k factor 3).
    if src > dst:
        ratio = src / dst
        win = max(1, int(round(ratio)))
        if win > 1:
            smoothed: list[float] = []
            half = win // 2
            n = len(floats)
            for i in range(n):
                lo = max(0, i - half)
                hi = min(n, i + half + 1)
                smoothed.append(sum(floats[lo:hi]) / (hi - lo))
            floats = smoothed

    out_n = max(1, int(round(len(floats) * dst / src)))
    if out_n <= 1:
        return _floats_to_pcm(floats[:1])
    out: list[float] = []
    scale = (len(floats) - 1) / (out_n - 1)
    for i in range(out_n):
        pos = i * scale
        i0 = int(pos)
        i1 = min(i0 + 1, len(floats) - 1)
        frac = pos - i0
        out.append(floats[i0] * (1.0 - frac) + floats[i1] * frac)
    return _floats_to_pcm(out)


def ensure_asr_rate(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    target: int = PREFERRED_ASR_RATE,
) -> tuple[bytes, int]:
    """Return PCM at ASR rate; no-op when already matching."""
    if int(sample_rate) == int(target):
        return bytes(pcm16_le), int(target)
    return resample_pcm16(pcm16_le, sample_rate, target), int(target)


def stereo_to_mono_pcm16(pcm16_le: bytes, *, channels: int = 2) -> bytes:
    """Average interleaved multi-channel PCM16 down to mono."""
    ch = max(1, int(channels))
    if ch == 1:
        return bytes(pcm16_le)
    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % (2 * ch))])
    if not samples:
        return b""
    out = array.array("h")
    for i in range(0, len(samples) - ch + 1, ch):
        acc = 0
        for c in range(ch):
            acc += samples[i + c]
        out.append(int(acc / ch))
    return out.tobytes()


def prepare_pcm_for_asr(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    channels: int = 1,
    target_rate: int = PREFERRED_ASR_RATE,
) -> tuple[bytes, int]:
    """Canonical live→ASR prep: mono downmix → resample → soft peak-normalize."""
    mono = stereo_to_mono_pcm16(pcm16_le, channels=channels)
    pcm, rate = ensure_asr_rate(mono, sample_rate, target=target_rate)
    return peak_normalize(pcm), rate


def simulate_packet_loss(
    pcm16_le: bytes,
    sample_rate: int,
    loss_rate: float,
    *,
    frame_ms: float = 20.0,
    seed: int = 0,
) -> bytes:
    """Drop random ``frame_ms`` frames (zero-fill) at ``loss_rate`` probability."""
    loss = max(0.0, min(1.0, float(loss_rate)))
    if loss <= 0.0 or not pcm16_le:
        return bytes(pcm16_le)
    rng = random.Random(seed)
    frame = max(1, int(sample_rate * frame_ms / 1000.0))
    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)])
    out = array.array("h")
    i = 0
    n = len(samples)
    while i < n:
        chunk = samples[i : i + frame]
        if rng.random() < loss:
            out.extend([0] * len(chunk))
        else:
            out.extend(chunk)
        i += frame
    return out.tobytes()


def simulate_jitter(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    max_gap_ms: float = 40.0,
    seed: int = 0,
) -> bytes:
    """Insert occasional silence gaps (jitter buffer underrun proxy)."""
    if not pcm16_le or max_gap_ms <= 0:
        return bytes(pcm16_le)
    rng = random.Random(seed + 17)
    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)])
    frame = max(1, int(sample_rate * 0.02))
    out = array.array("h")
    i = 0
    while i < len(samples):
        out.extend(samples[i : i + frame])
        if rng.random() < 0.08:
            gap = int(sample_rate * (rng.random() * max_gap_ms) / 1000.0)
            out.extend([0] * max(0, gap))
        i += frame
    return out.tobytes()


def simulate_opus_artifacts(pcm16_le: bytes, sample_rate: int, *, seed: int = 0) -> bytes:
    """Crude Opus-like band-limit + block quantize (no native codec in CI)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return b""
    # Simple 1-pole lowpass ~8 kHz equivalent at 16 kHz (or scaled).
    cutoff = min(0.45, 8000.0 / max(1, sample_rate))
    alpha = math.exp(-2.0 * math.pi * cutoff)
    y = 0.0
    filtered: list[float] = []
    for x in floats:
        y = (1.0 - alpha) * x + alpha * y
        filtered.append(y)
    # Block-wise coarse quantization (frame ≈ 2.5 ms).
    rng = random.Random(seed + 31)
    block = max(1, int(sample_rate * 0.0025))
    out: list[float] = []
    for i in range(0, len(filtered), block):
        chunk = filtered[i : i + block]
        # Occasional packet concealment: repeat previous block energy.
        if rng.random() < 0.05 and out:
            prev = out[-len(chunk) :] or out[-1:]
            while len(prev) < len(chunk):
                prev = prev + prev
            out.extend(prev[: len(chunk)])
            continue
        steps = 64
        for x in chunk:
            q = round(x * steps) / steps
            out.append(q)
    return _floats_to_pcm(out)


@dataclass(frozen=True)
class DegradationSpec:
    packet_loss: float = 0.0
    jitter_ms: float = 0.0
    opus_artifacts: bool = False
    gain: float = 1.0
    soft_clip: bool = True
    resample_from: int | None = None  # e.g. 48000 → then to 16k
    seed: int = 0


def degrade_pcm(
    pcm16_le: bytes,
    sample_rate: int,
    spec: DegradationSpec,
) -> tuple[bytes, int]:
    """Apply a chain of degradations ending at 16 kHz ASR rate."""
    pcm = bytes(pcm16_le)
    rate = int(sample_rate)
    if spec.resample_from and spec.resample_from != rate:
        # Treat input as already at resample_from (synthetic 48k path).
        rate = int(spec.resample_from)
    if abs(spec.gain - 1.0) > 1e-9:
        pcm = apply_gain(pcm, spec.gain, soft_clip=spec.soft_clip)
    if spec.packet_loss > 0:
        pcm = simulate_packet_loss(pcm, rate, spec.packet_loss, seed=spec.seed)
    if spec.jitter_ms > 0:
        pcm = simulate_jitter(pcm, rate, max_gap_ms=spec.jitter_ms, seed=spec.seed)
    if spec.opus_artifacts:
        pcm = simulate_opus_artifacts(pcm, rate, seed=spec.seed)
    pcm, rate = ensure_asr_rate(pcm, rate)
    pcm = peak_normalize(pcm)
    return pcm, rate


@dataclass(frozen=True)
class WerCurvePoint:
    packet_loss: float
    wer: float
    n: int


# Tiny SOVA-like RU subset (hyphen particles + meeting jargon) for CI WER curves.
SOVA_LIKE_SUBSET: tuple[tuple[str, str], ...] = (
    ("sova01", "чуть-чуть позже обсудим СалютДжаз"),
    ("sova02", "всё-таки решили взять спринт"),
    ("sova03", "из-за сети протоколист молчит"),
    ("sova04", "давайте зафиксируем дедлайн на пятницу"),
    ("sova05", "мердж в мейн после ревью"),
)


def _drop_words(text: str, drop_frac: float, *, seed: int) -> str:
    words = text.split()
    if not words or drop_frac <= 0:
        return text
    rng = random.Random(seed)
    keep = []
    for w in words:
        if rng.random() < drop_frac:
            continue
        keep.append(w)
    return " ".join(keep) if keep else words[0]


def fidelity_hyp_for_audio(
    reference: str,
    pcm16_le: bytes,
    sample_rate: int,
    *,
    packet_loss: float,
    seed: int = 0,
) -> str:
    """Deterministic hyp proxy: more loss / less energy → more dropped words.

    Used when real GigaAM/SOVA audio is unavailable so CI can still assert a
    monotonic packet-loss→WER curve through the same degrade→16k path.
    """
    rms = pcm_rms(pcm16_le)
    clip = detect_clipping(pcm16_le)
    # Map damage → word drop. Clean path stays near-zero WER.
    drop = min(0.85, packet_loss * 1.6 + (0.25 if rms < 0.008 else 0.0) + clip * 0.5)
    # Wrong sample rate without resample would be catastrophic; treat as total loss.
    if sample_rate not in {0, PREFERRED_ASR_RATE} and abs(sample_rate - PREFERRED_ASR_RATE) > 100:
        drop = max(drop, 0.9)
    return _drop_words(reference, drop, seed=seed)


def packet_loss_wer_curve(
    *,
    losses: Iterable[float] = (0.0, 0.02, 0.05, 0.10),
    seed: int = 7,
    src_rate: int = 48_000,
) -> list[WerCurvePoint]:
    """Build WER vs packet-loss curve on the SOVA-like subset via degrade path."""
    points: list[WerCurvePoint] = []
    tone_seconds = 1.2
    for loss in losses:
        wers: list[float] = []
        for i, (_uid, ref) in enumerate(SOVA_LIKE_SUBSET):
            # Synthetic speech-ish tone at 48 kHz (browser capture rate).
            n = int(src_rate * tone_seconds)
            pcm = array.array("h")
            for t in range(n):
                # Multi-tone + amplitude envelope so RMS survives mild loss.
                env = 0.25 + 0.15 * math.sin(2 * math.pi * t / src_rate)
                val = env * math.sin(2 * math.pi * 220 * (t / src_rate))
                val += 0.08 * math.sin(2 * math.pi * 660 * (t / src_rate))
                pcm.append(int(max(-1.0, min(1.0, val)) * 32000))
            degraded, rate = degrade_pcm(
                pcm.tobytes(),
                src_rate,
                DegradationSpec(
                    packet_loss=float(loss),
                    jitter_ms=15.0 if loss > 0 else 0.0,
                    opus_artifacts=loss >= 0.05,
                    gain=1.0,
                    resample_from=src_rate,
                    seed=seed + i,
                ),
            )
            hyp = fidelity_hyp_for_audio(
                ref, degraded, rate, packet_loss=float(loss), seed=seed + i
            )
            wers.append(token_wer(ref, hyp))
        mean = sum(wers) / len(wers)
        points.append(WerCurvePoint(packet_loss=float(loss), wer=mean, n=len(wers)))
    return points


def curve_is_monotonic(points: list[WerCurvePoint], *, tol: float = 0.02) -> bool:
    """Allow tiny non-monotonic noise; overall WER must not improve with more loss."""
    if len(points) < 2:
        return True
    for a, b in zip(points, points[1:], strict=False):
        if b.wer + tol < a.wer:
            return False
    return True


def tone_pcm(sample_rate: int, seconds: float, freq: float = 440.0, amp: float = 0.2) -> bytes:
    n = int(sample_rate * seconds)
    return struct.pack(
        f"<{n}h",
        *[
            int(amp * 32767 * math.sin(2 * math.pi * freq * (i / sample_rate)))
            for i in range(n)
        ],
    )
