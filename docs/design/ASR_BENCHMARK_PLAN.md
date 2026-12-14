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

## 5. Pass / fail vs NFR (owner §9) — task47 + Stage 1 #253

Raw task47: [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json) (2026-12-13).  
Raw Stage 1: `docs/research/asr-stage1-spike-raw.json` (#253, 2026-12-14). Итоги: [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md).

| Gate | Result | Class |
|------|--------|-------|
| ΔWER **community INT8−FP32** ≤0.5 pp | **FAIL +6,945 п.п.** (0.52871−0.459265); community FP32 WER == official FP32 | **[измерение]** #253 |
| ΔWER **experimental ORT INT8−official FP32** ≤0.5 pp | **FAIL +2,414 п.п.** (0.483405−0.459265); UNTRUSTED dynamic QUInt8 | **[измерение]** #253 |
| ΔWER **INT8−prod v2_rnnt** (separate!) | **~+14.9 п.п.** (0.52871−0.380267 ≈ +14.8) | **[измерение]**/**[расчёт]** task47 |
| Silero INT8 WER (task47 matrix) | **0.431** vs 0.529 w/o VAD (trim changes input) | **[измерение]** |
| Silero crosstalk / lexical proxy (synth) | **OK** 8 cases; `mean_ref_missing_vad_only=0` | **[измерение]** #253 |
| RTF Balanced ≤0.15 | **PASS** ORT @intra4 | **[измерение]** |
| Peak ASR RSS ≤1.5 GB (isolated Linux) | community INT8 ~495 **PASS**; experimental ~913 **PASS**; official FP32 ~1892 **FAIL**; prod ~1937 **FAIL** | **[измерение]** #253 |
| Cold start ≤5 s | **Mixed** (см. raw isolated_rss / runs) | **[измерение]** |
| Official `to_onnx` FP32 | **OK** | **[измерение]** #253 |
| Official Sber INT8 recipe | **SKIPPED** | **[измерение]** #253 |
| Distro / Win 16 GB / 8 h | **NOT RUN** (Win launcher in #253) | — |

## 6. Environment honesty

| Env | Status |
|-----|--------|
| Linux Cloud Agent | task47 ORT matrix **RUN** |
| Windows 10/11 x64 16 GB no admin | **Required for GO**; **NOT RUN** |
| PowerShell 5.1 packaging | **NOT RUN** |

## 7. Spike handoff (bc-013fc64e) — closed for docs

Store: `internal/task47-spike/task47_asr_migration_bench.py` + `task47-asr-migration-raw.json`.  
**Architect decision:** script **not** in `scripts/` (absolute paths + community INT8); raw JSON **is** in `docs/research/` for review evidence.

Stage 1 Linux measurements (#253): **complete** — see [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md). Remaining before migrate GO: official/trusted INT8 that passes ΔWER ≤0.5 pp; Windows 16 GB owner run; distro/soak.