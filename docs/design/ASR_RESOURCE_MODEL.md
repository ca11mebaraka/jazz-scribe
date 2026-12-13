# ASR Resource Model

**Status:** research (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
**Companion:** [`ASR_MIGRATION_ASSESSMENT.md`](ASR_MIGRATION_ASSESSMENT.md).  
**Evidence:** [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json); store `internal/task47-spike/README.md`.

Classes: **[измерение]** · **[бенчмарк]** · **[расчёт]** · **[гипотеза]**.

## 1. Definitions

| Symbol | Definition | Cite |
|--------|------------|------|
| RTF | `processing_time / audio_duration` | `selftest/offline.py:548-550` |
| incoming_speech_rate | fraction of wall time that is speech across **active** talkers (not participant count) | owner §6.2 **[гипотеза]** model |
| worker_utilization | `RTF × incoming_speech_rate` (single worker, serial ASR) | owner §6.2 **[расчёт]** |
| sustainable throughput | max speech-seconds/sec with utilization ≤ 0.7 (30% headroom) | **[гипотеза]** headroom |

### RSS methodology (обязательно читать)

| Method | What it is | Use for NFR «RAM ASR ≤1.5 GB»? |
|--------|------------|-------------------------------|
| **A. Accumulated matrix RSS** | `runs[].peak_rss_mb` = process `ru_maxrss` after **sequential** configs in one Python process | **No** — confounds configs (weights stay mapped). Values ~2–4.8 GB. |
| **B. Isolated subprocess RSS** | `isolated_peak_rss_subprocess[]` — fresh process per config (`_isolated_rss_worker.py`), 8 utt, intra=4 | **Yes (authoritative for comparing stacks)** on this Linux spike |

`measurement_notes` in raw JSON state the same. Windows 16 GB laptop: **NOT RUN**.

## 2. Measured baselines

### 2.1 Authoritative peak RSS (isolated subprocess) — **[измерение]**

| Config | isolated peak RSS MiB | vs NFR ≤1536 MiB | Sample |
|--------|----------------------:|------------------|--------|
| prod `v2_rnnt` torch | **1914.7** | **FAIL** (AS-IS also over) | 8 utt, intra=4 |
| v4 e2e RNNT FP32 ORT | **1325.3** | **PASS** | 8 utt |
| v4 e2e RNNT INT8 ORT (community) | **502.0** | **PASS** | 8 utt |
| v4 INT8 + Silero ONNX | **491.6** | **PASS** | 8 utt |
| v4 CTC INT8 ORT | **493.8** | **PASS** | 8 utt |

Caveats: 8 utt subset (not full 24); Linux Cloud Agent only; community INT8 untrusted for ship.

### 2.2 Accumulated matrix RSS (do **not** use for NFR)

Same process ran C0→C4; `ru_maxrss` climbed to ~**4.4–4.8 GB** and stayed flat across later ORT configs ([измерение] `runs[].peak_rss_mb`). That **~4.8 GB FAIL** narrative was an **artifact of methodology**, not isolated ASR footprint.

### 2.3 Quality / RTF matrix (full 24 utt, intra=4) — **[измерение]**

| Config | mean WER | RTF | cold_start_s (in-matrix) |
|--------|---------:|----:|-------------------------:|
| prod `v2_rnnt` | 0.380 | 0.055 | ~1.4–2.4 |
| v4 e2e RNNT FP32 ORT | 0.459 | 0.039 | first load up to **8.6**; later ~1.2 |
| v4 e2e RNNT INT8 ORT | 0.529 | 0.033 | ~0.5 |
| v4 INT8 + Silero | **0.431** | 0.051 | ~0.6 |
| v4 CTC INT8 | 0.404 | 0.022 | ~0.5 |

Silero row WER **0.431** (not 0.529): `with_vad` changes audio fed to ASR (trim non-speech; `vad_trimmed_fraction_mean≈0.135` on full matrix) — see assessment. INT8\* = community.

### 2.4 Prior HF spike (#247)

| Stack | Threads | RTF | Peak RSS MiB | Class |
|-------|--------:|----:|-------------:|-------|
| `v2_rnnt` | 1 | 0.1580 | 3500 | **[измерение]** #247 (not isolated ORT method) |
| `v4_rnnt` HF | 1 | 0.0905 | 2318 | **[измерение]** #247 |

## 3. Budget vs NFR (honest status)

| Bucket | Target | Status | Class |
|--------|--------|--------|-------|
| ASR peak RSS ≤1.5 GB | NFR | **PASS** for community INT8/FP32 ORT on **isolated** Linux subprocess; **FAIL** for prod v2 isolated 1915 MiB; accumulated ~4.8 GB **invalid for NFR** | **[измерение]** |
| INT8 on-disk | distro ASR ≤500 MB | INT8 encoder ~235 MiB **[измерение]** size; full zip / torch removal **NOT RUN** Win; trust **FAIL** | mixed |
| Silero ONNX | small | ~2.1 MiB | **[измерение]** |
| Per-stream VAD state | isolated | crosstalk not tested | **[гипотеза]** |
| Queue PCM | ≤300 s ≈ 9.6 MB | **[расчёт]** | |
| Chromium + bridge | outside ASR NFR | task29 | **[бенчмарк]** |

## 4. Scenario table (throughput **[расчёт]**)

`RTF_eff` = **0.033** INT8 RNNT @intra4 (**[измерение]** speed; quality not approved); duty 0.6 (**[гипотеза]**).  
`util = RTF_eff × concurrent_speakers × duty` — low for ≤5 concurrent. Bottleneck shifts to **WER / provenance / Windows**, not RTF, once isolated RSS PASSes.

## 5. Profiles → thread budget

| Profile | intra-op | Finding | Class |
|---------|----------|---------|-------|
| Eco (2) | 2 | Viable | **[измерение]** |
| Balanced (4) | 4 | Best RTF on 4c | **[измерение]** |
| Performance (8) | 8 | Often worse RTF (oversubscribe) | **[измерение]** |

## 6. Distro size model

| Layer | AS-IS | Observed / TO-BE | Class |
|-------|-------|------------------|-------|
| Weights | ~449 MiB v2 | community INT8 ~235 MiB; FP32 sibling ~896 MiB in cache | **[бенчмарк]** / **[измерение]** |
| torch wheel | in full zip | remove if ORT-only | **[гипотеза]** savings; Win **NOT RUN** |

## 7. Cold start — **[измерение]** (task47)

Method: wall to model ready / first segment (`cold_start_s` in raw runs + isolated worker).

| Observation | Value | vs NFR ≤5 s |
|-------------|------:|-------------|
| First FP32 ORT load in matrix | **8.597** s | **FAIL** (cold cache / first session) |
| Later FP32 / INT8 / Silero / CTC in matrix | ~0.5–1.3 s | **PASS** |
| Isolated subprocess cold_start | prod 2.73; FP32 1.87; INT8 0.85; Silero 0.92; CTC 0.77 | **PASS** |

Do **not** claim «cold start not measured for ORT» — it was measured; status is **mixed** (first-load FAIL possible, steady PASS).
