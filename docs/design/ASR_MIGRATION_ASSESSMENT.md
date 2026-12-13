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

1. **PyTorch + gigaam 0.1.0 + torch 2.5.1** in portable full zip — heavy CPU/RAM footprint; first RU download ~449 MiB weights ([бенчмарк]/product docs `packaging/models.manifest.json`, `profiles.py:30`).
2. Peak RSS Linux task47 for prod `v2_rnnt`: **2034 / 3193 / 3549 MiB** @ intra-op 2/4/8 ([измерение] raw JSON) — above owner NFR «ASR ≤1.5 GB».
3. Default VAD is **energy**; Silero path uses **torch.hub** (`vad.py:40-71`) — not torch-free, may hit network/DLP.
4. Soft queue overflow **drops oldest** audio (`pipeline.py:172-173`) — conflicts with owner «no silent loss» policy if alerts ignored.
5. Longform workarounds for gigaam ~25 s limit (20 s chunks, pause-snap) — ADR-0015; complexity tied to PyTorch package.

### Осуществимость

| Слой | Feasibility | Evidence |
|------|-------------|---------|
| Silero ONNX without torch | **Shown** via `onnx_asr.load_vad('silero')` on Linux | task47 runs `*_silero_*` **[измерение]**; product still torch.hub |
| GigaAM v4 via HF/transformers | **Shown** on Linux | PR #247 **[измерение]** |
| GigaAM v4 FP32/INT8 + ORT Linux | **Shown** (`onnx_asr` + ORT 1.32.0) | task47 raw **[измерение]**; INT8 = **community** `istupakov/gigaam-v4-onnx` (not trusted Sber) |
| Official Sber `to_onnx` export in spike | **SKIPPED** | raw `official_onnx_export_probe.status=SKIPPED` **[измерение]** |
| GigaAM v4 INT8 + ORT on Windows portable | **Unproven** | Win PS 5.1 **NOT RUN** |
| Drop PyTorch from production distro | **Conditional** | ORT path runs without transformers; prod C0 still used torch in same process tree |

### Выигрыш производительности

- Task47 @ intra4, 24 synthetic utt, Linux Xeon 4c ([измерение] raw):

| Config | mean WER | RTF | peak RSS MiB | cold_start_s |
|--------|---------:|----:|-------------:|-------------:|
| C0 prod `v2_rnnt` | **0.380** | 0.0551 | 3192.6 | 2.382 |
| C1 v4 e2e RNNT FP32 ORT | 0.459 | 0.0387 | 4776.8 | 1.173 |
| C2 v4 e2e RNNT INT8 ORT (community) | 0.529 | **0.0330** | 4776.8 | 0.464 |
| C3 C2 + Silero ONNX | 0.529 | 0.0343 | 4776.8 | 0.583 |
| C4 v4 CTC INT8 ORT (community) | 0.404 | **0.0222** | 4776.8 | 0.474 |

- RTF: ORT stacks **faster** than prod at intra4 ([измерение]).
- WER: all v4 ORT configs **worse** than prod; community INT8 RNNT **+14.8 pp** vs C0 ([измерение] / **[расчёт]** delta).
- `intra_op=8` often **slower** RTF than 4 (e.g. INT8 RNNT 0.0898 vs 0.0330) — oversubscription ([измерение]).

### RAM и размер дистрибутива

| Item | Value | Class |
|------|-------|-------|
| Peak RSS C0 @intra2 | 2034 MiB | **[измерение]** |
| Peak RSS C1–C4 (ORT) | ~4757–4777 MiB | **[измерение]** — **fails** NFR ≤1.5 GB; **higher** than C0 @intra2 |
| Community ONNX blobs cached (sum) | ~1379 MiB (incl. ~896 MiB + ~235 MiB weights) | **[измерение]** artifact sizes in raw |
| Silero ONNX blob | ~2.1 MiB | **[измерение]** |
| Windows zip / no-torch distro | unknown | **NOT RUN** |

### Качество

- Keep `v2_rnnt` as quality baseline on this synthetic set ([измерение] task47 + #247).
- ΔWER community INT8 RNNT vs FP32 ORT: **+6.9 pp** (0.529−0.459) — **fails** NFR ≤0.5 pp ([измерение]/[расчёт]).
- ΔWER community CTC INT8 vs C0: **+2.3 pp** — still above 0.5 pp gate ([измерение]/[расчёт]).
- Silero ONNX gate did **not** change mean WER vs INT8 without VAD on this corpus ([измерение]).
- HF public Golos tables remain **[бенчмарк]** only — not product fixtures.

### Трудоёмкость (чел.-ч, **[гипотеза]** ranges)

See [`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md): ~80 / 140 / 240 until production readiness. Stage1 INT8 **trust** now longer (community path rejected for GO).

### Риски и блокеры

Confirmed by task47: **R-WER**, **R-INT8** (community), **R-RAM** (ORT peak ~4.8 GB), official export skipped, Windows still **NOT RUN**. Register: [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md).

### Неподтверждённые гипотезы (остаются)

1. **Trusted** self-exported FP32/INT8 meets WER/RAM NFR on Win 16 GB laptop.  
2. Distro ASR ≤500 MB without torch after packaging.  
3. Silero ONNX reduces word-cuts vs energy (WER unchanged here; cut metric null in raw).  
4. Shared provider scales to 20–50 participants.  
5. System CPU avg ≤15% with Chromium bridge.

### Необходимые эксперименты (ещё)

1. Official `to_onnx` FP32 (probe was SKIPPED) + own INT8 with SHA256.  
2. Cold-process RSS isolation (task47 peaks may retain prior loads — same caveat as #247).  
3. Windows 16 GB no-admin package + NFR.  
4. Per-stream Silero state crosstalk tests.

Script stays store-only (`task47_asr_migration_bench.py`); raw evidence committed as `docs/research/task47-asr-migration-raw.json`.

### Вердикт

## **CONDITIONAL GO** (research / official-export PoC only) — **NO-GO** for production default swap

Task47 **strengthens NO-GO** for shipping community INT8 + ORT as-is: WER and peak RSS gates fail on Linux synthetic; provenance not Sber-official.

**Conditions to reopen product GO** (unchanged in spirit, now evidence-backed):

1. Trusted artifacts from official export (+ reproducible INT8), SHA256 + SBOM — **not** `istupakov/gigaam-v4-onnx` alone.  
2. ΔWER INT8 vs FP32 ≤0.5 pp **and** WER vs C0 acceptable to owner; RTF ≤0.15 (ORT already can) with peak ASR RSS meeting revised or measured NFR.  
3. Silero ONNX per-stream state verified.  
4. Queue: no silent loss.  
5. Portable freeze without required PyTorch for RU; Windows package smoke.  
6. Rollback: keep `v2_rnnt` until equivalence.

Until then: **do not** change `PROFILE_MODELS` / ADR-0007 defaults.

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
| Quality (task47 synth) | Best WER 0.380 **[измерение]** | WER 0.459 **[измерение]** | Community INT8 WER 0.529; +Silero same **[измерение]** |
| Speed @intra4 | RTF 0.055 **[измерение]** | RTF 0.039 **[измерение]** | RTF 0.033 **[измерение]** |
| Peak RSS | 2.0–3.5 GB **[измерение]** | ~4.8 GB **[измерение]** | ~4.8 GB **[измерение]** |
| Provenance | Portable pins | Community/onnx_asr; official export SKIPPED | Community INT8 **untrusted** |
| Recommendation now | **Keep default** | PoC only if official export | **NO-GO ship** until trusted+gates |

## 3. NFR realism check (owner §9)

| NFR | Realistic? | Method | Note |
|-----|------------|--------|------|
| System RAM ≤3 GB | Unlikely with Chromium bridge | Tree RSS (`runtime_memory.py`) | Bridge historically multi-GB **[бенчмарк]** task29 |
| ASR RAM ≤1.5 GB | **Not met** on task47 Linux | Peak RSS | ORT ~4.8 GB; C0 ≥2.0 GB **[измерение]** |
| CPU avg ≤15% / peak ≤40% | Needs Win laptop | perf / ETW | **NOT RUN** |
| RTF ≤0.15 | **Met** for ORT @intra2/4; C0 @intra2 also met (0.094) | task47 | **[измерение]** |
| Cold start ≤5 s | Mixed | task47 `cold_start_s` | First FP32 8.6 s FAIL; later often OK **[измерение]** |
| E2E P95 ≤5 s | Unknown live | run_meta | **NOT RUN** |
| Distro ASR ≤500 MB | Unknown Win zip | `package-windows` | **NOT RUN**; cache blobs ~1.4 GB sum **[измерение]** |
| INT8 ΔWER ≤0.5 pp | **Failed** community RNNT | task47 | +6.9 pp vs FP32 **[измерение]** |
| 0 loss/dup; ≥8 h | Partial / NOT RUN | soak | `vad_empty_segments=0` **[измерение]** |
| No PyTorch / no admin | Conditional | packaging | ORT path shown; Win **NOT RUN** |

Propose alternate NFR if needed: **ASR process ≤2.5 GB**, **system with bridge ≤6–8 GB**, **RTF ≤0.20 @ Eco** — mark as **[гипотеза]** until Win measure.

## 4. Compatibility & security

- Keep `AsrEngine` interface (`asr/base.py`) for dual-stack.
- SHA256 models in manifest (extend `models.manifest.json`); offline-only after first provision.
- Forbid runtime `trust_remote_code` / torch.hub in production path (DLP).
- SBOM: `packaging/sbom.json` pattern; regenerate on freeze change.
- Licenses: GigaAM MIT (HF/GitHub); Silero check upstream license at pin; ORT Microsoft license — cite in ADR when pinning versions.

## 5. What this PR contains

Documentation only (+ optional `scripts/` spikes later). **No** production default change. PR must **not** merge without owner approval.
