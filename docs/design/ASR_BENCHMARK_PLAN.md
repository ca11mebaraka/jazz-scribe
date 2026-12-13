# ASR Benchmark Plan — Migration Suite

**Status:** research plan (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
**Reuse:** `scripts/spike_gigaam_v2_v3_v4_bench.py` ([PR #247](https://github.com/ca11mebaraka/jazz-scribe/pull/247)); product scoring `selftest/normalize.py`, `selftest/scorer.py`; offline RTF `selftest/offline.py:548-550`.  
**Privacy:** **only** `src/jazz_scribe/selftest/fixtures/` synthetic audio/JSON. Real meetings **forbidden**.

## 1. Configurations under test

| ID | Configuration | Notes |
|----|---------------|-------|
| C0 | Production AS-IS: `v2_rnnt` / `v2_ctc` via `gigaam==0.1.0` + energy VAD | Baseline |
| C1 | GigaAM v4 FP32 + ORT (official export, no INT8) | Requires trusted ONNX |
| C2 | GigaAM v4 RNN-T INT8 + ORT | Primary candidate |
| C3 | C2 + Silero VAD ONNX segmentation | Full TO-BE path |
| C4 | GigaAM CTC INT8 + ORT (if available) | Compare to RNNT |

Same audio order, same `normalize_text` for WER/CER. e2e punct: optional second metric (`metric_quality=spike_punct`) per task46 design note §2.2.

## 2. Corpus slices (synthetic)

| Slice | Fixtures | Covers |
|-------|----------|--------|
| Clean RU | `smoke_ru`, `meeting_ru` | Baseline |
| IT / hard terms | `hard_terms_ru` | Brands, jargon |
| Fast speech | `fast_speech_ru` | Rate |
| Multi-speaker | `multi_speaker_ru`, `three_speakers_ru`, `five_speakers_ru` | Attribution (ID from fixtures, not diarization) |
| Interruptions / noise | `interruptions_ru`, `noise_ru` | **BLOCKED** if no `audio/*.wav` (#247 skipped) — generate synthetic WAV or mark SKIP |

Do **not** use SOVA/real downloads for this privacy-bound migration spike unless owner reopens policy.

## 3. Metrics

| Metric | Definition / tool | Class when filled |
|--------|-------------------|-------------------|
| WER / CER | product scorer | **[измерение]** |
| RTF | ASR wall / audio | **[измерение]** |
| Peak RSS | `runtime_memory` / spike RSS | **[измерение]** |
| CPU avg/peak | process CPU% over run | **[измерение]** Win **NOT RUN** here |
| CPU time / audio min | as #247 | **[измерение]** |
| Cold start | session ready | **[измерение]** |
| First segment latency | enqueue→hyp | **[измерение]** |
| E2E P50/P95/P99 | pipeline | **[измерение]** |
| Timestamp error | vs fixture bounds if present | **[измерение]** / SKIP |
| Distro size | `package-windows.ps1` artifact | **NOT RUN** (no Win PS 5.1) |
| Loss / dup segments | queue counters | **[измерение]** |
| VAD word cuts | ref alignment edge errors | **[измерение]** / **[гипотеза]** labeling |
| 8 h stability | `long-meeting-sim` / soak | Plan; **NOT RUN** in docs PR |

ΔWER INT8 vs FP32: report pp difference separately.

## 4. Thread / profile matrix

For C1–C3: Eco/Balanced/Performance (`intra_op` 2/4/≤8), `JAZZ_ASR_CPU_THREADS` aligned, ORT `SessionOptions` matched.  
1 vs 4 **worker** processes as in #247 — document whether ORT sessions shared or isolated.

## 5. Pass / fail vs NFR (owner §9)

| Gate | Pass | Fail action |
|------|------|-------------|
| ΔWER INT8−FP32 | ≤0.5 pp on mean of fixture set | Block product GO; consider FP32 ORT |
| RTF Balanced | ≤0.15 on C2/C3 | Tune threads / accept waiver |
| Peak ASR RSS | ≤1.5 GB cold+peak | Revise NFR or reject INT8 claim |
| Segment loss | 0 under nominal; documented under stress | Fix queue policy |
| No torch import in C3 path | `sys.modules` probe | Fail torch-free goal |

## 6. Environment honesty

| Env | Status |
|-----|--------|
| Linux Cloud Agent | Used for #46; OK for ORT Linux spikes |
| Windows 10/11 x64 16 GB no admin | **Required for GO**; **NOT available** to this architect agent |
| PowerShell 5.1 packaging | **NOT RUN** — write so; do not invent zip sizes |

## 7. Spike handoff (bc-013fc64e)

Store path: `/cursor/stores/bc-d14fbe22-65b3-4004-9019-49c9785ae4c9/internal/task47-spike/`.  
Present as of 2026-12-13: `task47_asr_migration_bench.py` (header: *store-only; do not land in product tree*; uses community HF INT8 `istupakov/gigaam-v4-onnx` with explicit non-official provenance).

**Architect decision (this PR):** **do not** commit that file into `scripts/` yet — hardcoded `/agent/repos/…` paths, and owner §5.2 forbids treating unverified third-party INT8 as trusted product artifacts. Re-land after: relative paths, official/`to_onnx` FP32 path first, INT8 only behind `--allow-untrusted` + SHA256 vs self-export.

Until cleaned scripts + results land: metrics for C1–C4 marked **PENDING** / **BLOCKED**.
