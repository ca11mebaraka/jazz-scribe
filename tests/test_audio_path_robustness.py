"""Unit tests for SOVA robustness degrade + optional soft preprocess levers."""

from __future__ import annotations

from jazz_scribe.asr.postprocess import pcm_rms
from jazz_scribe.audio_path import (
    DegradationSpec,
    SoftPreprocessOptions,
    add_noise,
    add_reverb,
    band_limit_telephony,
    degrade_pcm,
    hard_clip_pcm,
    high_pass_pcm,
    opus_roundtrip,
    pre_emphasis_pcm,
    soft_denoise_pcm,
    soft_preprocess_pcm,
    tone_pcm,
)


def test_add_noise_raises_rms_at_low_snr() -> None:
    pcm = tone_pcm(16_000, 0.4, amp=0.25)
    noisy = add_noise(pcm, 16_000, snr_db=5.0, color="white", seed=3)
    assert len(noisy) == len(pcm)
    assert pcm_rms(noisy) > pcm_rms(pcm) * 0.9


def test_pink_noise_and_reverb_preserve_length() -> None:
    pcm = tone_pcm(16_000, 0.3, amp=0.2)
    pink = add_noise(pcm, 16_000, snr_db=10.0, color="pink", seed=1)
    wet = add_reverb(pcm, 16_000, rt60_s=0.45)
    assert len(pink) == len(pcm)
    assert len(wet) == len(pcm)


def test_telephony_8k_roundtrip_length() -> None:
    pcm = tone_pcm(16_000, 0.25, amp=0.2)
    out = band_limit_telephony(pcm, 16_000)
    assert abs(len(out) - len(pcm)) <= 4


def test_hard_clip_increases_near_full_scale_energy() -> None:
    pcm = tone_pcm(16_000, 0.2, amp=0.15)
    clipped = hard_clip_pcm(pcm, threshold=0.08)
    assert pcm_rms(clipped) > pcm_rms(pcm)


def test_opus_roundtrip_returns_pcm() -> None:
    pcm = tone_pcm(16_000, 0.25, amp=0.2)
    out = opus_roundtrip(pcm, 16_000, bitrate_kbps=24)
    assert len(out) >= len(pcm) // 2
    assert pcm_rms(out) > 0.01


def test_degrade_spec_snr_chain() -> None:
    pcm = tone_pcm(16_000, 0.3, amp=0.2)
    out, rate = degrade_pcm(
        pcm,
        16_000,
        DegradationSpec(snr_db=10.0, noise_color="pink", seed=9, skip_final_normalize=True),
    )
    assert rate == 16_000
    assert len(out) == len(pcm)


def test_soft_preprocess_levers_are_optional_noop() -> None:
    pcm = tone_pcm(16_000, 0.3, amp=0.2)
    assert soft_preprocess_pcm(pcm, 16_000, None) == pcm
    assert soft_preprocess_pcm(pcm, 16_000, SoftPreprocessOptions()) == pcm
    hp = high_pass_pcm(pcm, 16_000, cutoff_hz=80.0)
    dn = soft_denoise_pcm(pcm, 16_000)
    pe = pre_emphasis_pcm(pcm, coef=0.97)
    assert len(hp) == len(pcm) and len(dn) == len(pcm) and len(pe) == len(pcm)
    pre = soft_preprocess_pcm(
        pcm,
        16_000,
        SoftPreprocessOptions(high_pass_hz=80.0, soft_denoise=True, agc=True, pre_emphasis=0.97),
    )
    assert len(pre) == len(pcm)
