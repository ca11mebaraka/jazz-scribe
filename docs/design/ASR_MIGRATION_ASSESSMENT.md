# ASR Migration Assessment — GigaAM v4 INT8 + ORT + Silero VAD

**Status:** research only (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
**Base:** `origin/main` @ `0963edd9e0905531e253f703de9c333670699030`.  
**Inputs:** store `internal/task46-design-note-ru.md`, `internal/task46-dev-spike-report-ru.md`, [PR #247](https://github.com/ca11mebaraka/jazz-scribe/pull/247); task #47 spike raw [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json) (`generated_at` 2026-12-13T05:43:31Z, schema `jazz-scribe.task47.asr-migration-bench.v1`).  
**Related:** [`ASR_TARGET_ARCHITECTURE.md`](../architecture/ASR_TARGET_ARCHITECTURE.md), [`ASR_RESOURCE_MODEL.md`](ASR_RESOURCE_MODEL.md), [`ASR_BENCHMARK_PLAN.md`](ASR_BENCHMARK_PLAN.md), [`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md), [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md), [ADR-0017](../adr/0017-asr-gigaam-v4-ort-silero-assessment.md).

Legend for every quantitative claim: **[измерение]** · **[бенчмарк]** · **[расчёт]** · **[гипотеза]**.

---

## Executive Summary

### Недостатки AS-IS

1. **PyTorch + gigaam 0.1.0 + torch 2.5.1** in portable full zip; first RU download ~449 MiB ([бенчмарк] `models.manifest.json`, `profiles.py:30`).
2. Isolated peak RSS prod `v2_rnnt` **1915 MiB** — already **over** NFR «ASR ≤1.5 GB» ([измерение] `isolated_peak_rss_subprocess`).
3. Default VAD **energy**; Silero via **torch.hub** (`vad.py:40-71`).
4. Soft queue overflow drops oldest (`pipeline.py:172-173`).
5. Longform pause-snap complexity (ADR-0015) tied to PyTorch gigaam limit ~25 s.

### Осуществимость

| Слой | Feasibility | Evidence |
|------|-------------|---------|
| Silero ONNX without torch | **Shown** | task47 `*_silero_*` **[измерение]** |
| v4 HF/transformers | **Shown** (#46) | PR #247 |
| v4 FP32/INT8 + ORT Linux | **Shown** | task47; INT8 = **community** (untrusted for ship) |
| Official Sber `to_onnx` | **SKIPPED/BLOCKED** in spike | raw + store README |
| Windows portable | **Unproven** | PS 5.1 **NOT RUN** |

### Выигрыш производительности / качество (task47)

Full corpus **24 utt**, intra=4 — WER/RTF **[измерение]**. Peak RSS below = **isolated subprocess (8 utt)** — authoritative for NFR; see [`ASR_RESOURCE_MODEL.md`](ASR_RESOURCE_MODEL.md) §1–2.

| Config | mean WER | RTF | isolated RSS MiB | NFR RAM ≤1.5 GB |
|--------|---------:|----:|-----------------:|-----------------|
| C0 prod `v2_rnnt` | **0.380** | 0.055 | **1915** | **FAIL** (AS-IS) |
| C1 v4 e2e RNNT FP32 ORT | 0.459 | 0.039 | **1325** | **PASS** |
| C2 v4 e2e RNNT INT8 ORT (community) | 0.529 | **0.033** | **502** | **PASS** |
| C3 C2 + Silero ONNX | **0.431** | 0.051 | **492** | **PASS** |
| C4 v4 CTC INT8 ORT | 0.404 | **0.022** | **494** | **PASS** |

**Accumulated** matrix `runs[].peak_rss_mb` ~**4.4–4.8 GB** = one process after sequential loads — **not** NFR evidence ([измерение] + methodology note in raw).

**Два разных ΔWER (не смешивать):**

| Delta | Formula | Value | NFR / gate |
|-------|---------|------:|------------|
| **A. INT8 vs FP32** (e2e RNNT, no VAD) | 0.52871 − 0.459265 | **+6.9 п.п.** | NFR ≤0.5 п.п. → **FAIL** **[измерение]/[расчёт]** |
| **B. v4 INT8 vs prod v2_rnnt** | 0.52871 − 0.380267 | **+14.8 п.п.** (≈+14.9 при округлении 0.529−0.380) | owner quality vs baseline → **FAIL** **[измерение]/[расчёт]** |

**Silero:** WER **0.431** vs INT8 without VAD **0.529** (Δ **−9.8 п.п.** on full 24 utt) **[измерение]**.  
Почему лучше, не «магия модели»: `with_vad` **меняет вход** ASR — режет неречевые куски (`vad_trimmed_fraction_mean≈0.135`); меньше мусора в hyp на этом синтетическом корпусе. Это **не** доказательство лучшего INT8 и **не** lexical word-cut counter (тот **BLOCKED**). Token-level обрезание речи отдельно не измерено (store README).

`intra_op=8` часто хуже RTF, чем 4 ([измерение]).

### RAM и размер дистрибутива

| Item | Value | Class / NFR |
|------|-------|-------------|
| Isolated INT8 / Silero / CTC RSS | ~492–502 MiB | **[измерение]** → NFR ASR ≤1.5 GB **PASS** (Linux) |
| Isolated FP32 RSS | 1325 MiB | **[измерение]** → **PASS** |
| Isolated prod RSS | 1915 MiB | **[измерение]** → **FAIL** |
| Accumulated matrix ~4.8 GB | invalid for stack compare | **[измерение]** methodology artifact |
| INT8 encoder blob | ~235 MiB | **[измерение]** size; trust FAIL |
| Win zip / no-torch | unknown | **NOT RUN** |

### Качество (итог)

- Baseline: keep `v2_rnnt` on this synth set.
- NFR ΔWER INT8−FP32 **FAIL** (+6.9 п.п.).
- vs prod INT8 RNNT **FAIL** (~+14.8…14.9 п.п.); with Silero still **+5.1 п.п.** vs prod (0.431−0.380) **[расчёт]**.
- CTC INT8 closer (+2.3 п.п. vs prod) but still >0.5 п.п. spirit vs C0.

### Трудоёмкость

[`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md): ~80 / 140 / 240 чел.-ч (**[гипотеза]**). Trust/export path remains critical path.

### Риски и блокеры

**R-WER**, **R-INT8** (community), official export skipped, Windows **NOT RUN**.  
**R-RAM:** пересмотрен — isolated INT8 **meets** ≤1.5 GB on Linux; do not cite ~4.8 GB as TO-BE footprint. Prod AS-IS isolated also fails 1.5 GB. Register: [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md).

### Неподтверждённые гипотезы

1. Trusted self-export INT8/FP32 repeats RAM PASS + closes WER on Win 16 GB.  
2. Distro ASR ≤500 MB without torch after packaging.  
3. Silero improves real meetings without harmful word cuts (token-level **BLOCKED**).  
4. Multi-participant scaling / system CPU ≤15% with Chromium.

### Необходимые эксперименты (ещё)

1. Official `to_onnx` + own INT8 + SHA256 (not community alone).  
2. Isolated RSS on **full** 24 utt + Windows.  
3. Lexical VAD cut metrics; per-stream state crosstalk.  
4. Win package smoke.

Script store-only; raw (paths redacted to `$HF_HUB_CACHE/…`) in `docs/research/task47-asr-migration-raw.json`.

### Вердикт

## **CONDITIONAL GO** (research / export PoC) — **NO-GO** product default / INT8 ship

**Stage 1 (#251/#253) — 2026-12-14:** official `to_onnx` FP32 **OK**; official Sber INT8 **SKIPPED**; ΔWER community INT8−FP32 **FAIL +6,945 п.п.**; experimental ORT dynamic INT8−official FP32 **FAIL +2,414 п.п.** (UNTRUSTED); Silero synth crosstalk **OK** (8); Win **NOT RUN**. Канон: [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md).

**RAM (isolated Linux, #253):** community INT8 ~495 MiB **PASS**; experimental ~913 PASS; official FP32 ~1892 / prod ~1937 **FAIL** ≤1.5 ГБ. Accumulated ~4.8 GB — **не** методика NFR.

**Блокеры product GO:** оба доступных INT8 пути **FAIL** гейт ΔWER ≤0.5 п.п.; нет trusted Sber INT8; INT8 vs prod **~+14.9 п.п.**; Win **NOT RUN**.

**Conditions:** trusted INT8 + WER gates; Silero multi-stream on real meetings if privacy allows; portable freeze; Windows smoke; keep `v2_rnnt` rollback.

Until then: **do not** change `PROFILE_MODELS` / ADR-0007.

---

## 1. AS-IS fact base (code)

| Topic | Fact | Cite |
|-------|------|------|
| Engines | `gigaam`, `faster_whisper`, `mock` | `asr/factory.py`, architecture README |
| RU auto | GigaAM first | ADR-0007, `factory.py` |
| Profiles | fast=`v2_ctc`, balanced/quality=`v2_rnnt` | `config.py:84-91` |
| VAD default | `energy`; silero opt-in | `cli.py:101`, `vad.py:34-37` |
| Queue | async worker + `queue.Queue`; serialize transcribe | `pipeline.py:211-226` |
| Soft backlog | `max_queued_audio_seconds` default 300; overflow drops oldest | `pipeline.py:107`, `:172-173` |
| Deps | `gigaam==0.1.0`, ORT 1.17.3, torch 2.5.1 CPU | `portable-constraints.txt`, `package-windows.ps1:387-397` |
| Privacy | Local processing; no hidden cloud ASR | `docs/privacy.md` |

## 2. Comparison of three options (summary)

| | A Current stack | B v4 FP32 + ORT | C v4 INT8 + ORT + Silero ONNX |
|--|-----------------|-----------------|-------------------------------|
| Quality (24 utt) | WER 0.380 **[измерение]** | 0.459 **[измерение]** | INT8 0.529; +Silero **0.431** **[измерение]** |
| Speed @intra4 | RTF 0.055 | 0.039 | INT8 0.033 / +Silero 0.051 |
| Peak RSS (isolated) | **1915** MiB FAIL NFR | **1325** PASS | **~492–502** PASS |
| Peak RSS (accumulated) | do not use | ~4.8 GB artifact | same artifact |
| Provenance | Portable pins | official FP32 **OK** (#253); community hub still available | community INT8 **untrusted**; experimental ORT INT8 **untrusted**; Sber INT8 **SKIPPED** |
| Recommendation | **Keep default** | PoC export done; WER still worse than prod | **NO-GO ship** — ΔWER gates FAIL |

## 3. NFR realism check (owner §9)

| NFR | Status | Method | Note |
|-----|--------|--------|------|
| System RAM ≤3 GB | Unlikely w/ Chromium | tree RSS | **[бенчмарк]** task29 |
| ASR RAM ≤1.5 GB | **PASS** ORT INT8/FP32 isolated Linux; **FAIL** prod isolated 1915 | `isolated_peak_rss_subprocess` | **[измерение]**; ~4.8 GB = wrong method |
| CPU avg/peak | Unknown Win | — | **NOT RUN** |
| RTF ≤0.15 | **PASS** ORT @intra2/4 | task47 | **[измерение]** |
| Cold start ≤5 s | **Mixed** | `cold_start_s` | first FP32 8.6 FAIL; steady/isolated often PASS **[измерение]** |
| E2E P95 ≤5 s | Unknown | — | **NOT RUN** |
| Distro ASR ≤500 MB | Unknown Win zip | — | INT8 blob ~235 MiB **[измерение]** size |
| INT8 ΔWER ≤0.5 pp vs FP32 | **FAIL** community +6.945; experimental +2.414 п.п. | #253 spike | **[измерение]** |
| 0 loss/dup; ≥8 h | Partial | — | empty VAD segs 0; soak **NOT RUN** |
| No PyTorch / no admin | Conditional | — | ORT shown; Win **NOT RUN** |

Alternate NFR (if keeping PyTorch v2): ASR ≤2.5 GB — **[гипотеза]** until Win measure.

## 4. Compatibility & security

- Keep `AsrEngine` interface (`asr/base.py`) for dual-stack.
- SHA256 models in manifest (extend `models.manifest.json`); offline-only after first provision.
- Forbid runtime `trust_remote_code` / torch.hub in production path (DLP).
- SBOM: `packaging/sbom.json` pattern; regenerate on freeze change.
- Licenses: GigaAM MIT (HF/GitHub); Silero check upstream license at pin; ORT Microsoft license — cite in ADR when pinning versions.

## 5. What this PR contains

Documentation only (+ optional `scripts/` spikes later). **No** production default change. PR must **not** merge without owner approval.
