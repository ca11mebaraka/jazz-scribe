# SOVA channel robustness — 2026-12-06 (night)

Host: Linux cloud agent, 4 vCPU, CPU-only GigaAM `v2_rnnt` + current polish/quiet-clip.  
Script: `scripts/measure_sova_robustness.py`.  
Splits: stratified SOVA pick → **dev n=80** / **sealed n=80** (`splits.json`).  
Promote gate: sealed ΔWER ≤ **−0.5 pp** and clean regression ≤ 0. **No product defaults changed.**

## 1. Channel WER/CER vs clean (dev n=80)

| Condition | WER | CER | ΔWER vs clean | empty |
|-----------|----:|----:|--------------:|------:|
| **clean** | **0.072** | **0.034** | — | 0 |
| white SNR 20 dB | 0.094 | 0.045 | +2.2 pp | 0 |
| white SNR 10 dB | 0.117 | 0.051 | +4.5 pp | 0 |
| pink SNR 20 dB | 0.091 | 0.040 | +1.8 pp | 0 |
| pink SNR 10 dB | 0.112 | 0.057 | +4.0 pp | 0 |
| reverb RT60≈0.4 s | 0.112 | 0.051 | +4.0 pp | 0 |
| **reverb RT60≈0.7 s** | **0.134** | **0.076** | **+6.1 pp** | 1 |
| telephony 8 kHz | 0.080 | 0.037 | +0.8 pp | 0 |
| Opus 24 kbps | 0.068 | 0.033 | −0.5 pp\* | 0 |
| Opus 16 kbps | 0.074 | 0.036 | +0.1 pp | 0 |

\*Opus path runs through `peak_normalize` in `degrade_pcm`; slight “gain” vs clean-with-`skip_final_normalize` — not a claim that compression helps ASR.

**Worst conditions on this slice:** reverb RT0.7, white SNR10, pink SNR10 / reverb RT0.4.

Raw: `curves.json`, `gigaam_*_dev.json`.

## 2. Cheap levers (search on DEV only; sealed confirms)

Tried on worst DEV conditions (`reverb_rt07`, `white_snr10`): AGC/normalize, high-pass 80 Hz, pre-emphasis 0.97, VAD RMS 0.006 / 0.015.

| Lever | Cond (dev) | ΔWER worst | ΔWER clean | DEV pass (≥0.5pp)? |
|-------|------------|-----------:|-----------:|:------------------:|
| agc_normalize | reverb_rt07 | 0.0 | 0.0 | no |
| highpass80 | reverb_rt07 | 0.0 | 0.0 | no |
| preemph_097 | reverb_rt07 | **−0.46 pp** | **+0.31 pp** | no (clean regress) |
| vad_rms_006 | reverb_rt07 | 0.0 | 0.0 | no |
| vad_rms_015 | reverb_rt07 | 0.0 | 0.0 | no |
| agc_normalize | white_snr10 | +0.31 pp | 0.0 | no |
| highpass80 | white_snr10 | 0.0 | 0.0 | no |
| preemph_097 | white_snr10 | **+2.5 pp** | +0.31 pp | no (hurts) |
| vad_rms_006 | white_snr10 | 0.0 | 0.0 | no |
| vad_rms_015 | white_snr10 | +0.77 pp | 0.0 | no |

### Sealed confirmation (best DEV deltas; not for tuning)

| Lever | Cond | ΔWER sealed | Δ clean | Promote? |
|-------|------|------------:|--------:|:--------:|
| preemph_097 | reverb_rt07 | −0.30 pp | +0.15 pp | **no** |
| agc_normalize | reverb_rt07 | +0.15 pp | 0.0 | **no** |

**Verdict:** no lever clears the 0.5 pp sealed gate without clean regression. Keep product audio path as-is; helpers stay measurement-only in `audio_path.soft_preprocess_pcm`.

Note: sealed clean WER (0.034) is easier than this DEV split (0.072) — strata by id are uneven; gate still absolute on sealed.

## 3. Long concat ≥20 min (looped SOVA)

SOVA corpus wall-clock is ~10.7 min; harness **loops** the 80 DEV clips with 400 ms pauses to ≥20 min.

| Metric | Value |
|--------|------:|
| duration | **1202 s** (~20.0 min), 298 slots / 4 loops |
| per-clip WER (unique) | 0.072 |
| long-file WER (joined refs) | **0.107** |
| Δ long − clips | **+3.5 pp** |
| boundary low token-hit | **2 / 80** unique (`01149`, `01303` — already bad short hyps, not joint-only) |
| RSS start → peak | 4123 → **4839 MB** (Δ **+716 MB** during long decode) |
| RSS while building loops | flat ~4134 MB (no progressive leak across loops) |
| wall (incl. per-clip first pass) | 103 s |

**Verdict (this robustness run):** chunk stitch at then-default 20 s / 0 overlap held for 20 min looped audio; WER gap vs per-clip was real (~3.5 pp) but boundary losses rare (2 garbage short hyps). RSS jumps once on the long decode, not a per-loop leak. **Later:** pause-snap + 0.5 s overlap promoted — see [`../pause-snap/`](../pause-snap/).

Raw: `long_concat.json`.

## 4. Reproduce

```bash
pip install -e ".[dev,evals-corpora,asr]"
jazz-scribe evals fetch-corpus sova
python3 scripts/measure_sova_robustness.py --n-dev 80 --n-sealed 80 --engines gigaam --long-target-s 1200
```

## 5. What did not help (honest)

- AGC / peak normalize as a default pre-ASR lever  
- High-pass 80 Hz  
- Pre-emphasis 0.97 (small reverb win, clean regression; fails 0.5 pp)  
- Looser/tighter EnergyVad RMS (0.006 / 0.015)  
- Any of the above as product default under the sealed ≥0.5 pp rule  
