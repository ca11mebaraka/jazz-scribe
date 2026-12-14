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

## 5. Pass / fail vs NFR (owner §9) — filled from task47

Raw: [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json) (Linux Cloud Agent, 2026-12-13). INT8 = **community** (not official).

| Gate | Result | Class |
|------|--------|-------|
| ΔWER **INT8−FP32** ≤0.5 pp (e2e RNNT, no VAD) | **FAIL** **+6.9 п.п.** (0.52871−0.459265) на **community** INT8; разбор гипотез + план проверки: [`ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md`](ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md) (#251). Official INT8 — **ожидается** | **[измерение]**/**[расчёт]** |
| ΔWER **INT8−prod v2_rnnt** (separate!) | **~+14.9 п.п.** (0.52871−0.380267 ≈ +14.8) | **[измерение]**/**[расчёт]** |
| Silero INT8 WER | **0.431** vs 0.529 w/o VAD (trim changes input; not model magic) | **[измерение]** |
| RTF Balanced ≤0.15 | **PASS** ORT @intra4 | **[измерение]** |
| Peak ASR RSS ≤1.5 GB | **PASS** isolated INT8/FP32 (~502 / 1325 MiB); **FAIL** if using accumulated ~4.8 GB (**wrong method**); prod isolated 1915 **FAIL** | **[измерение]** |
| Cold start ≤5 s | **Mixed**: first FP32 matrix 8.6 s FAIL; isolated/steady often PASS | **[измерение]** |
| Segment loss / VAD | empty=0; trim fraction ≈0.135 with Silero; lexical cuts **BLOCKED** | **[измерение]** partial |
| Official `to_onnx` | **SKIPPED** | **[измерение]** |
| Distro / Win / 8 h | **NOT RUN** | — |

## 6. Environment honesty

| Env | Status |
|-----|--------|
| Linux Cloud Agent | task47 ORT matrix **RUN** |
| Windows 10/11 x64 16 GB no admin | **Required for GO**; **NOT RUN** |
| PowerShell 5.1 packaging | **NOT RUN** |

## 7. Spike handoff (bc-013fc64e) — closed for docs

Store: `internal/task47-spike/task47_asr_migration_bench.py` + `task47-asr-migration-raw.json`.  
**Architect decision:** script **not** in `scripts/` (absolute paths + community INT8); raw JSON **is** in `docs/research/` for review evidence.

Remaining experiments (Stage 1 / #251): official export + own INT8 recipe, cold-process RSS, Windows NFR script, Silero crosstalk — see assessment ES and [`ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md`](ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md) §3.  
**Part 2 (architect):** after developer PR lands measurements — refresh §5 statuses and Stage 1 Done-when; no invented numbers.