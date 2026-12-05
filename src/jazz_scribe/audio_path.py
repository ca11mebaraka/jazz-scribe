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
import shutil
import struct
import subprocess
import tempfile
import wave
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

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


def _pink_noise(n: int, rng: random.Random) -> list[float]:
    """Voss-McCartney-ish pink noise in ~[-1, 1]."""
    rows = [0.0] * 7
    out: list[float] = []
    for i in range(n):
        white = rng.uniform(-1.0, 1.0)
        for r in range(7):
            if i % (1 << r) == 0:
                rows[r] = rng.uniform(-1.0, 1.0)
        pink = white * 0.1 + sum(rows) / 7.0
        out.append(max(-1.0, min(1.0, pink * 0.35)))
    return out


def add_noise(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    snr_db: float,
    color: str = "white",
    seed: int = 0,
) -> bytes:
    """Mix white/pink noise at target SNR (dB) relative to signal RMS."""
    del sample_rate  # rate-agnostic in sample domain
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return pcm16_le
    sig_rms = math.sqrt(sum(x * x for x in floats) / len(floats))
    if sig_rms <= 1e-9:
        return pcm16_le
    noise_rms = sig_rms / (10.0 ** (float(snr_db) / 20.0))
    rng = random.Random(seed)
    if color == "pink":
        noise = _pink_noise(len(floats), rng)
    else:
        noise = [rng.uniform(-1.0, 1.0) for _ in floats]
    n_rms = math.sqrt(sum(x * x for x in noise) / len(noise)) or 1.0
    scale = noise_rms / n_rms
    mixed = [floats[i] + noise[i] * scale for i in range(len(floats))]
    return _floats_to_pcm(mixed, soft_clip=True)


def add_reverb(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    rt60_s: float = 0.4,
    wet: float = 0.35,
) -> bytes:
    """Lightweight comb-filter reverb (no native deps)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats or rt60_s <= 0:
        return pcm16_le
    delays_ms = (29.0, 37.0, 53.0, 67.0)
    out = list(floats)
    for d_ms in delays_ms:
        delay = max(1, int(sample_rate * d_ms / 1000.0))
        # Decay so energy ~ -60 dB at rt60.
        feedback = 10.0 ** (-3.0 * (d_ms / 1000.0) / max(rt60_s, 1e-3))
        feedback = min(0.85, max(0.05, feedback))
        buf = [0.0] * delay
        idx = 0
        wet_line: list[float] = []
        for x in floats:
            y = buf[idx]
            buf[idx] = x + y * feedback
            idx = (idx + 1) % delay
            wet_line.append(y)
        for i, y in enumerate(wet_line):
            out[i] += wet * y
    peak = max(abs(x) for x in out) or 1.0
    if peak > 0.95:
        out = [x * (0.95 / peak) for x in out]
    return _floats_to_pcm(out, soft_clip=True)


def band_limit_telephony(pcm16_le: bytes, sample_rate: int) -> bytes:
    """Simulate narrowband telephony: downsample to 8 kHz then back to ``sample_rate``."""
    pcm8, rate8 = ensure_asr_rate(pcm16_le, sample_rate, target=8_000)
    assert rate8 == 8_000
    pcm_back, rate = ensure_asr_rate(pcm8, 8_000, target=sample_rate)
    return pcm_back if rate == sample_rate else resample_pcm16(pcm_back, rate, sample_rate)


def hard_clip_pcm(pcm16_le: bytes, *, threshold: float = 0.5) -> bytes:
    """Hard-clip samples above ``threshold`` (fraction of full scale)."""
    floats = _pcm_to_floats(pcm16_le)
    thr = max(0.05, min(1.0, float(threshold)))
    clipped = [max(-thr, min(thr, x)) for x in floats]
    # Rescale so peaks sit near full scale (typical overdriven mic).
    return _floats_to_pcm([x / thr for x in clipped], soft_clip=False)


def opus_roundtrip(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    bitrate_kbps: int = 24,
) -> bytes:
    """Encode/decode via ffmpeg libopus when available; else coarse Opus-like artifacts."""
    if not pcm16_le:
        return pcm16_le
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return simulate_opus_artifacts(pcm16_le, sample_rate, seed=bitrate_kbps)
    with tempfile.TemporaryDirectory(prefix="jazz-opus-") as td:
        src = Path(td) / "in.wav"
        dst = Path(td) / "out.wav"
        ogg = Path(td) / "mid.opus"
        with wave.open(str(src), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm16_le)
        enc = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-c:a",
            "libopus",
            "-b:a",
            f"{int(bitrate_kbps)}k",
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            str(ogg),
        ]
        dec = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(ogg),
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-sample_fmt",
            "s16",
            str(dst),
        ]
        try:
            subprocess.run(enc, check=True, timeout=60)
            subprocess.run(dec, check=True, timeout=60)
        except (subprocess.SubprocessError, OSError):
            return simulate_opus_artifacts(pcm16_le, sample_rate, seed=bitrate_kbps)
        with wave.open(str(dst), "rb") as wf:
            return wf.readframes(wf.getnframes())


def high_pass_pcm(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    cutoff_hz: float = 80.0,
) -> bytes:
    """One-pole high-pass (optional pre-ASR lever; off by default)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return pcm16_le
    rc = 1.0 / (2.0 * math.pi * max(1.0, cutoff_hz))
    dt = 1.0 / max(1, sample_rate)
    alpha = rc / (rc + dt)
    out: list[float] = []
    prev_x = floats[0]
    prev_y = 0.0
    for x in floats:
        y = alpha * (prev_y + x - prev_x)
        out.append(y)
        prev_x, prev_y = x, y
    return _floats_to_pcm(out, soft_clip=True)


def pre_emphasis_pcm(pcm16_le: bytes, *, coef: float = 0.97) -> bytes:
    """Simple first-difference pre-emphasis (optional; off by default)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return pcm16_le
    c = max(0.0, min(0.99, float(coef)))
    out = [floats[0]]
    for i in range(1, len(floats)):
        out.append(floats[i] - c * floats[i - 1])
    return _floats_to_pcm(out, soft_clip=True)


def soft_denoise_pcm(
    pcm16_le: bytes,
    sample_rate: int,
    *,
    noise_gate_db: float = -35.0,
    attack_ms: float = 10.0,
) -> bytes:
    """Very light RMS noise gate (pure Python; optional, off by default)."""
    floats = _pcm_to_floats(pcm16_le)
    if not floats:
        return pcm16_le
    frame = max(1, int(sample_rate * attack_ms / 1000.0))
    thr = 10.0 ** (noise_gate_db / 20.0)
    out: list[float] = []
    for i in range(0, len(floats), frame):
        chunk = floats[i : i + frame]
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        gain = 1.0 if rms >= thr else max(0.15, rms / max(thr, 1e-9))
        out.extend(x * gain for x in chunk)
    return _floats_to_pcm(out, soft_clip=True)


@dataclass(frozen=True)
class SoftPreprocessOptions:
    """Optional light cleanups before VAD/ASR — all off by default."""

    high_pass_hz: float | None = None
    soft_denoise: bool = False
    agc: bool = False  # stronger peak normalize (lower min_peak)
    normalize_target_peak: float = 0.35
    pre_emphasis: float | None = None  # e.g. 0.97


def soft_preprocess_pcm(
    pcm16_le: bytes,
    sample_rate: int,
    options: SoftPreprocessOptions | None = None,
) -> bytes:
    """Apply optional local levers (no heavy deps). No-op when options empty/None."""
    opts = options or SoftPreprocessOptions()
    pcm = bytes(pcm16_le)
    if opts.high_pass_hz and opts.high_pass_hz > 0:
        pcm = high_pass_pcm(pcm, sample_rate, cutoff_hz=opts.high_pass_hz)
    if opts.pre_emphasis is not None and opts.pre_emphasis > 0:
        pcm = pre_emphasis_pcm(pcm, coef=float(opts.pre_emphasis))
    if opts.soft_denoise:
        pcm = soft_denoise_pcm(pcm, sample_rate)
    if opts.agc:
        pcm = peak_normalize(
            pcm,
            target_peak=opts.normalize_target_peak,
            min_peak=0.004,
            max_peak=0.98,
        )
    return pcm


@dataclass(frozen=True)
class DegradationSpec:
    packet_loss: float = 0.0
    jitter_ms: float = 0.0
    opus_artifacts: bool = False
    gain: float = 1.0
    soft_clip: bool = True
    resample_from: int | None = None  # e.g. 48000 → then to 16k
    seed: int = 0
    # Robustness harness (SOVA subset curves)
    snr_db: float | None = None
    noise_color: str = "white"  # white | pink
    reverb_rt60_s: float | None = None
    telephony_8k: bool = False
    opus_bitrate_kbps: int | None = None
    hard_clip_threshold: float | None = None
    skip_final_normalize: bool = False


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
    if spec.hard_clip_threshold is not None:
        pcm = hard_clip_pcm(pcm, threshold=float(spec.hard_clip_threshold))
    if spec.snr_db is not None:
        pcm = add_noise(
            pcm,
            rate,
            snr_db=float(spec.snr_db),
            color=spec.noise_color,
            seed=spec.seed,
        )
    if spec.reverb_rt60_s is not None and spec.reverb_rt60_s > 0:
        pcm = add_reverb(pcm, rate, rt60_s=float(spec.reverb_rt60_s))
    if spec.telephony_8k:
        pcm = band_limit_telephony(pcm, rate)
    if spec.packet_loss > 0:
        pcm = simulate_packet_loss(pcm, rate, spec.packet_loss, seed=spec.seed)
    if spec.jitter_ms > 0:
        pcm = simulate_jitter(pcm, rate, max_gap_ms=spec.jitter_ms, seed=spec.seed)
    if spec.opus_bitrate_kbps is not None:
        pcm = opus_roundtrip(pcm, rate, bitrate_kbps=int(spec.opus_bitrate_kbps))
    elif spec.opus_artifacts:
        pcm = simulate_opus_artifacts(pcm, rate, seed=spec.seed)
    pcm, rate = ensure_asr_rate(pcm, rate)
    if not spec.skip_final_normalize:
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
        *[int(amp * 32767 * math.sin(2 * math.pi * freq * (i / sample_rate))) for i in range(n)],
    )
