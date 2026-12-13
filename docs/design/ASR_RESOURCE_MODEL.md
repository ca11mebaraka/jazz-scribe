# ASR Resource Model

**Status:** research (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
**Companion:** [`ASR_MIGRATION_ASSESSMENT.md`](ASR_MIGRATION_ASSESSMENT.md).

Classes: **[измерение]** · **[бенчмарк]** · **[расчёт]** · **[гипотеза]**.

## 1. Definitions

| Symbol | Definition | Cite |
|--------|------------|------|
| RTF | `processing_time / audio_duration` | `selftest/offline.py:548-550` |
| incoming_speech_rate | fraction of wall time that is speech across **active** talkers (not participant count) | owner §6.2 **[гипотеза]** model |
| worker_utilization | `RTF × incoming_speech_rate` (single worker, serial ASR) | owner §6.2 **[расчёт]** |
| sustainable throughput | max speech-seconds/sec with utilization ≤ 0.7 (30% headroom) | **[гипотеза]** headroom |

## 2. Measured baselines

### 2.1 Task #47 ORT matrix (primary for this ADR pack)

Source: [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json) (2026-12-13T05:43:31Z).  
Env: Linux Xeon 4c/4t, Python 3.12.3, `onnxruntime==1.32.0`, `onnx_asr==0.13.0`, torch 2.5.1 for C0; Win PS 5.1 **NOT RUN**.  
Corpus: 24 synthetic utt (`smoke_ru`…`hard_terms_ru`), audio_s≈144.8.

| Config (intra_op) | WER | RTF | CPU·s/audio·min | peak RSS MiB | cold_start_s | Class |
|-------------------|----:|----:|----------------:|-------------:|-------------:|-------|
| prod v2_rnnt (2) | 0.380 | 0.0942 | 10.70 | 2034.3 | 3.244 | **[измерение]** |
| prod v2_rnnt (4) | 0.380 | 0.0551 | 11.73 | 3192.6 | 2.382 | **[измерение]** |
| prod v2_rnnt (8) | 0.380 | 0.0807 | 13.02 | 3549.0 | 1.720 | **[измерение]** |
| v4 e2e RNNT FP32 ORT (2) | 0.459 | 0.0401 | 5.63 | 4756.7 | 8.597 | **[измерение]** |
| v4 e2e RNNT FP32 ORT (4) | 0.459 | 0.0387 | 9.30 | 4776.8 | 1.173 | **[измерение]** |
| v4 e2e RNNT FP32 ORT (8) | 0.459 | 0.0923 | 22.14 | 4776.8 | 1.302 | **[измерение]** |
| v4 e2e RNNT INT8 ORT (2)* | 0.529 | 0.0375 | 5.28 | 4776.8 | 1.560 | **[измерение]** |
| v4 e2e RNNT INT8 ORT (4)* | 0.529 | 0.0330 | 7.95 | 4776.8 | 0.464 | **[измерение]** |
| v4 e2e RNNT INT8 ORT (8)* | 0.529 | 0.0898 | 21.53 | 4776.8 | 0.539 | **[измерение]** |
| INT8 + Silero (4)* | 0.529 | 0.0343 | 8.21 | 4776.8 | 0.583 | **[измерение]** |
| v4 CTC INT8 ORT (4)* | 0.404 | 0.0222 | 5.31 | 4776.8 | 0.474 | **[измерение]** |

\*INT8 weights: community HF `istupakov/gigaam-v4-onnx` — **not** trusted official Sber INT8 (`trust_notes` in raw).

Caveat: peak RSS may accumulate across sequential configs in one process ([измерение] with known bias) — cold-process isolation still recommended (**[гипотеза]** lower true ORT-only RSS possible but unproven).

### 2.2 Prior HF spike (#247) — transformers path

| Stack | Threads | RTF | Peak RSS MiB | Class |
|-------|--------:|----:|-------------:|-------|
| `v2_rnnt` | 1 | 0.1580 | 3500 | **[измерение]** #247 |
| `v4_rnnt` HF | 1 | 0.0905 | 2318 | **[измерение]** #247 |
| `v4_ctc` HF | 4 | 0.0332 | 2510 | **[измерение]** #247 |

Product docs RSS ~2 GB for v2_rnnt: **[бенчмарк]** `profiles.py:30`.

Windows 16 GB Intel laptop: **NOT RUN**.

## 3. Budget breakdown (TO-BE targets vs task47)

| Bucket | Target NFR | Observed | Class |
|--------|------------|----------|-------|
| ASR peak RSS | ≤1.5 GB | ORT ~4.8 GB; C0 2.0–3.5 GB | target **[гипотеза]**; obs **[измерение]** **FAIL** |
| INT8 weights on disk | ≤ ? / distro ≤500 MB ASR | community blobs ~235 MiB (+ ~896 MiB sibling in cache) | **[измерение]** size; trust **FAIL** |
| Silero ONNX | small | ~2.1 MiB | **[измерение]** |
| Per-stream VAD state | isolated | not crosstalk-tested | **[гипотеза]** |
| Queue PCM | ≤300 s ≈ 9.6 MB | unchanged | **[расчёт]** |
| Chromium + bridge | outside ASR | task29 | **[бенчмарк]** |

## 4. Scenario table (participants × concurrent speakers)

Assumptions for **[расчёт]**: single shared ASR worker; `RTF_eff` = **0.033** from community INT8 RNNT @intra4 (**[измерение]** speed; **not** quality-approved); speech_rate = concurrent_speakers × 0.6 duty (**[гипотеза]**).

`util = RTF_eff × concurrent_speakers × duty`

| Scenario | N part. | Conc. speak | util @ RTF0.033 | Queue risk | Class |
|----------|--------:|------------:|----------------:|------------|-------|
| Dialog | 2 | 1 | 0.020 | Low | **[расчёт]** |
| Small | 5 | 1–2 | 0.020–0.040 | Low | **[расчёт]** |
| Meeting | 10 | 1–3 | 0.020–0.059 | Low | **[расчёт]** |
| Large | 20 | 1–5 | 0.020–0.099 | Low–med | **[расчёт]** |
| Stress | 50 | ≤10 | ≤0.198 | Med | **[расчёт]** |

With prod C0 RTF=0.055 @intra4 (**[измерение]**): util still low at ≤5 concurrent under 0.6 duty.  
Bottleneck on this machine is **RAM/quality**, not RTF headroom ([измерение] + **[расчёт]**).

**Caveat:** VAD/scheduler/IPC overhead not in spike RTF (**[гипотеза]** +10–20% wall).

## 5. Profiles → thread budget

| Profile | intra-op | Task47 finding | Class |
|---------|----------|----------------|-------|
| Eco (2) | 2 | Viable; FP32 cold_start first load 8.6 s | **[измерение]** |
| Balanced (4) | 4 | **Best RTF** for ORT RNNT/CTC on 4c host | **[измерение]** |
| Performance (≤8) | 8 | Often **worse** RTF (oversubscribe) | **[измерение]** |

`inter_op=1`. Prefer Balanced on 4-core; do not default Performance=8 on 4c (**[измерение]**).

## 6. Distro size model

| Layer | AS-IS | TO-BE / observed | Class |
|-------|-------|------------------|-------|
| GigaAM weights | ~449 MiB v2 | community INT8 ~235 MiB (+ large FP32 sibling ~896 MiB in cache) | AS-IS **[бенчмарк]**; TO-BE size **[измерение]** untrusted |
| torch CPU wheel | included when not `-SkipGigaAM` | remove if ORT-only | **[гипотеза]** savings |
| onnxruntime | 1.17.3 now | likely 1.23.x for git GigaAM | **[док]** git pyproject |
| transformers | not in portable | avoid in prod path | Design goal |

Full zip size delta: **NOT RUN** on Windows packaging.

## 7. Cold start

Not measured for ORT load. Method: wall clock from process start → first `InferenceSession` ready → first segment. Target ≤5 s NFR = **[гипотеза]** until spike.
