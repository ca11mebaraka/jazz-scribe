# ASR Migration Assessment — GigaAM v4 INT8 + ORT + Silero VAD

**Status:** research only (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
**Base:** `origin/main` @ `0963edd9e0905531e253f703de9c333670699030`.  
**Inputs:** store `internal/task46-design-note-ru.md`, `internal/task46-dev-spike-report-ru.md`, [PR #247](https://github.com/ca11mebaraka/jazz-scribe/pull/247) (`spike/gigaam-v2-v3-v4` @ `d51464ba`).  
**Related:** [`ASR_TARGET_ARCHITECTURE.md`](../architecture/ASR_TARGET_ARCHITECTURE.md), [`ASR_RESOURCE_MODEL.md`](ASR_RESOURCE_MODEL.md), [`ASR_BENCHMARK_PLAN.md`](ASR_BENCHMARK_PLAN.md), [`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md), [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md), [ADR-0017](../adr/0017-asr-gigaam-v4-ort-silero-assessment.md).

Legend for every quantitative claim: **[измерение]** · **[бенчмарк]** · **[расчёт]** · **[гипотеза]**.

---

## Executive Summary

### Недостатки AS-IS

1. **PyTorch + gigaam 0.1.0 + torch 2.5.1** in portable full zip — heavy CPU/RAM footprint; first RU download ~449 MiB weights ([бенчмарк]/product docs `packaging/models.manifest.json`, `profiles.py:30`).
2. Peak RSS on Linux spike for `v2_rnnt` ~**3500 MiB** @1 thread ([измерение] PR #247 table) — above owner NFR «ASR ≤1.5 GB» (**[гипотеза]** NFR may need revision or different process accounting).
3. Default VAD is **energy**; Silero path uses **torch.hub** (`vad.py:40-71`) — not torch-free, may hit network/DLP.
4. Soft queue overflow **drops oldest** audio (`pipeline.py:172-173`) — conflicts with owner «no silent loss» policy if alerts ignored.
5. Longform workarounds for gigaam ~25 s limit (20 s chunks, pause-snap) — ADR-0015; complexity tied to PyTorch package.

### Осуществимость

| Слой | Feasibility | Evidence |
|------|-------------|---------|
| Silero ONNX without torch | **High** technically | Official discussion: ONNX standalone possible — snakers4/silero-vad #569 (2024-11) **[бенчмарк/док]**; product still torch.hub today |
| GigaAM v4 via HF/transformers | **Shown** on Linux | PR #247 **[измерение]** |
| GigaAM v4 INT8 + ORT CPU on Windows portable | **Unproven** | Official `to_onnx` exists (HF v4 README, 2026-12-13) **[док]**; INT8 + Win package **BLOCKED** here |
| Drop PyTorch from production distro | **Conditional** | Requires ORT path + Whisper fallback strategy; Whisper today needs CT2 not necessarily torch, but GigaAM path does |

### Выигрыш производительности

- HF v4 vs v2 on synthetic 24 utt (Linux Xeon 4c): `v4_rnnt` RTF **0.0905** vs `v2_rnnt` **0.1580** @1 thread ([измерение] #247).
- Same run: mean WER **worse** (`0.429` vs `0.380`) — **no quality win** on this corpus ([измерение]).
- ORT INT8 speedup vs HF FP32: **[гипотеза]** — not measured.

### RAM и размер дистрибутива

| Item | AS-IS | TO-BE claim | Class |
|------|-------|-------------|-------|
| Peak RSS `v2_rnnt` | ~3500 MiB Linux spike | ≤1500 MiB ASR NFR | AS-IS **[измерение]**; TO-BE **[гипотеза]** unmet by #46 |
| Weights on disk v2 | ~449 MiB | v4 ONNX INT8 unknown | AS-IS **[бенчмарк]** manifest; TO-BE **BLOCKED** |
| Zip + torch | CPU torch 2.5.1 in full zip | No torch | Goal **[гипотеза]**; Windows zip size **NOT RUN** |

### Качество

- Synthetic relative ranking: keep `v2_rnnt` for WER until real-speech or richer synthetic gate ([измерение] #247).
- Official public WER tables favor v4 vs v3 on Golos etc. ([бенчмарк] HF GigaAM-v4, retrieved 2026-12-13) — **not** jazz-scribe fixtures; do not treat as product proof.
- INT8 WER delta ≤0.5 pp vs FP32: **[гипотеза]** / NFR — **unverified**.

### Трудоёмкость (чел.-ч, **[гипотеза]** ranges)

See [`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md): PoC+integration+packaging **optimistic ~80 / likely ~140 / pessimistic ~240** чел.-ч before production readiness (excludes unlimited Windows DLP iteration).

### Риски и блокеры

Top: untrusted INT8; fingerprint/O4 freeze rewrite; WER regression on RU tech speech; queue fairness; Windows NOT RUN. Full register: [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md).

### Неподтверждённые гипотезы

1. ORT INT8 meets RTF ≤0.15 and ASR RAM ≤1.5 GB on 16 GB Win laptop.  
2. Distro ASR payload ≤500 MB without torch.  
3. Silero ONNX reduces false truncations vs energy without hurting WER.  
4. Shared single provider scales to 20–50 participants with speech-rate ≪1.  
5. Owner NFR CPU avg ≤15% is realistic with Chromium bridge (tree RSS historically large — task #29 docs).

### Необходимые эксперименты

Plan: [`ASR_BENCHMARK_PLAN.md`](ASR_BENCHMARK_PLAN.md). Store spike `internal/task47-spike/task47_asr_migration_bench.py` (bc-013fc64e) — **not** copied into this PR (untrusted community INT8 + agent-absolute paths; see bench plan §7).  
**This environment:** no Windows PS 5.1 / Windows hardware — state **NOT RUN** for packaging/NFR on target SKU.

### Вердикт

## **CONDITIONAL GO** (research & PoC only) — **NO-GO** for production default swap

**Conditions to reopen product GO:**

1. Trusted INT8 (or FP32 ORT) artifacts with SHA256 + SBOM; reproducible from official export.  
2. Bench matrix §8 complete on **synthetic** fixtures: WER INT8 vs FP32 ≤0.5 pp **or** accepted waiver; RTF/RAM on target class CPU.  
3. Silero ONNX per-stream state verified (no cross-talk).  
4. Queue policy: zero silent loss under overload (or explicit user-visible defer).  
5. Portable freeze without required PyTorch for RU path; `path-size-v1` etalon rebuilt; Windows package smoke.  
6. Rollback path: keep `v2_rnnt` engine selectable until equivalence gate passes.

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
| Quality on #46 synth | Best WER (`v2_rnnt`) **[измерение]** | Unknown ORT; HF FP32 worse WER **[измерение]** | Unknown **[гипотеза]** |
| Speed | RTF 0.16 @1t **[измерение]** | Expect ≤ HF v4 **[гипотеза]** | Expect best **[гипотеза]** |
| No PyTorch | No | Possible **[гипотеза]** | Goal |
| Packaging risk | Known | High freeze churn | Highest |
| Recommendation now | **Keep default** | Spike only | Spike only if INT8 trusted |

## 3. NFR realism check (owner §9)

| NFR | Realistic? | Method | Note |
|-----|------------|--------|------|
| System RAM ≤3 GB | Unlikely with Chromium bridge | Tree RSS (`runtime_memory.py`) | Bridge historically multi-GB **[бенчмарк]** task29 docs |
| ASR RAM ≤1.5 GB | Possible only if ORT INT8 proven | Cold process RSS | Conflicts with #46 HF peaks **[измерение]** |
| CPU avg ≤15% / peak ≤40% | Needs Win laptop measure | perf / ETW | **NOT RUN** |
| RTF ≤0.15 | HF v4 @1t met; v2_rnnt missed | `offline.py` RTF def | **[измерение]** #247 |
| Cold start ≤5 s | Unknown ORT | wall to first ready | **BLOCKED** |
| E2E P95 ≤5 s | Pipeline+queue | run_meta latency | Need live synthetic |
| Distro ASR ≤500 MB | Conflicts with torch+449 MiB today | `package-windows` | **NOT RUN** Win |
| INT8 ΔWER ≤0.5 pp | Unknown | Bench plan | **гипотеза** |
| 0 loss/dup; ≥8 h | Policy + soak | chaos-soak / long-meeting-sim | Partial AS-IS tools |
| No PyTorch / no admin | Aligns with ADR-0004 goal | packaging | Conditional |

Propose alternate NFR if needed: **ASR process ≤2.5 GB**, **system with bridge ≤6–8 GB**, **RTF ≤0.20 @ Eco** — mark as **[гипотеза]** until Win measure.

## 4. Compatibility & security

- Keep `AsrEngine` interface (`asr/base.py`) for dual-stack.
- SHA256 models in manifest (extend `models.manifest.json`); offline-only after first provision.
- Forbid runtime `trust_remote_code` / torch.hub in production path (DLP).
- SBOM: `packaging/sbom.json` pattern; regenerate on freeze change.
- Licenses: GigaAM MIT (HF/GitHub); Silero check upstream license at pin; ORT Microsoft license — cite in ADR when pinning versions.

## 5. What this PR contains

Documentation only (+ optional `scripts/` spikes later). **No** production default change. PR must **not** merge without owner approval.
