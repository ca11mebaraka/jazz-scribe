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

## 2. Measured baselines (Linux Cloud Agent — not Windows laptop)

Source: PR #247 / `docs/research/gigaam-v2-v3-v4-spike-ru.md` (2026-12-13), Xeon 4c/4t.

| Stack | Threads | RTF | Peak RSS MiB | Class |
|-------|--------:|----:|-------------:|-------|
| `v2_ctc` | 1 | 0.1425 | 1965 | **[измерение]** |
| `v2_rnnt` | 1 | 0.1580 | 3500 | **[измерение]** |
| `v4_rnnt` HF | 1 | 0.0905 | 2318 | **[измерение]** |
| `v4_ctc` HF | 1 | 0.0837 | 2510 | **[измерение]** |
| `v4_rnnt` HF | 4 | 0.0370 | 2411 | **[измерение]** |

Product docs RSS ~2 GB for v2_rnnt: **[бенчмарк]** `profiles.py:30`, `models.manifest.json` — differs from spike peak (no cold isolation noted in #247).

Windows PS 5.1 / 16 GB Intel laptop: **NOT RUN**.

## 3. Budget breakdown (TO-BE targets)

| Bucket | Target | Class | Notes |
|--------|--------|-------|-------|
| ORT sessions (encoder/decoder/joiner) | part of ≤1.5 GB ASR | **[гипотеза]** | RNNT may need multiple sessions (HF ONNX API) |
| INT8 weights on disk | unknown ≤ ? | **BLOCKED** | Measure after export |
| Silero ONNX | tens of MiB | **[бенчмарк]** typical Silero ONNX small | Exact file size: spike |
| Per-stream VAD state | small vs audio buffers | **[гипотеза]** | Must not share across streams |
| Queue PCM / deferred WAV | ≤ `max_queued_audio_seconds` × 32 KB/s | **[расчёт]** 300 s ≈ 9.6 MB PCM | `pipeline.py` default 300 |
| Chromium + bridge | outside ASR budget | **[бенчмарк]** task29 | Dominates system RAM |

## 4. Scenario table (participants × concurrent speakers)

Assumptions for **[расчёт]**: single shared ASR worker; `RTF_eff` = 0.10 (**[гипотеза]** ORT INT8 between HF v4 0.09 and NFR 0.15); speech_rate = concurrent_speakers × 0.6 duty (**[гипотеза]**).

`util = RTF_eff × concurrent_speakers × duty`  
Backlog growth ≈ `(util − 1) × wall` when util > 1.

| Scenario | N part. | Conc. speak | util @ RTF0.10 | Queue risk | Class |
|----------|--------:|------------:|---------------:|------------|-------|
| Dialog | 2 | 1 | 0.06 | Low | **[расчёт]** |
| Small | 5 | 1–2 | 0.06–0.12 | Low | **[расчёт]** |
| Meeting | 10 | 1–3 | 0.06–0.18 | Low–med | **[расчёт]** |
| Large | 20 | 1–5 | 0.06–0.30 | Med | **[расчёт]** |
| Stress | 50 | ≤10 | ≤0.60 | High if duty↑ | **[расчёт]** |

If AS-IS `v2_rnnt` RTF=0.158 **[измерение]** and 5 concurrent full-duty speakers: util = 0.79 — near saturation (**[расчёт]**).  
Liquidation time for backlog B speech-seconds ≈ `B / (1/RTF − speech_in)` when positive (**[расчёт]**).

**Caveat:** VAD/scheduler/audio IPC overhead not in RTF spike (**[гипотеза]** add 10–20% wall).

## 5. Profiles → thread budget

| Profile | intra-op | Expected RTF vs Balanced | Class |
|---------|----------|--------------------------|-------|
| Eco (2) | 2 | slower | **[гипотеза]** |
| Balanced (4) | 4 | baseline | Aligns #247 4-thread |
| Performance (≤8) | ≤8 | diminishing returns | **[гипотеза]**; watch oversubscription with multi-session ORT |

`inter_op=1`. Multiple ORT sessions × intra-op can oversubscribe cores — measure sum threads (**[гипотеза]** risk R-THREAD).

## 6. Distro size model

| Layer | AS-IS | TO-BE | Class |
|-------|-------|-------|-------|
| GigaAM weights | ~449 MiB v2 | v4 ONNX INT8 TBD | AS-IS **[бенчмарк]**; TO-BE **BLOCKED** |
| torch CPU wheel | included when not `-SkipGigaAM` | remove if ORT-only | **[гипотеза]** savings multi-100 MB |
| onnxruntime | 1.17.3 now | likely 1.23.x for git GigaAM | **[док]** git pyproject |
| transformers | not in portable | avoid in prod path | Design goal |

Full zip size delta: **NOT RUN** on Windows packaging.

## 7. Cold start

Not measured for ORT load. Method: wall clock from process start → first `InferenceSession` ready → first segment. Target ≤5 s NFR = **[гипотеза]** until spike.
