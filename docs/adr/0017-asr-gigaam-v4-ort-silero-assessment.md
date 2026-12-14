# ADR-0017: Assessment — GigaAM v4 INT8 + ONNX Runtime + Silero VAD (no default change)

- Status: **proposed** (research decision only; does **not** supersede ADR-0007)
- Date: 2026-12-13; Stage 1 sync 2026-12-14
- Deciders: Principal Solution Architect (задача #47 / #251); Owner approval required for any later accepted migration ADR
- Tags: asr, gigaam, onnxruntime, silero, portable, windows

## Context and Problem Statement

Portable jazz-scribe RU ASR depends on PyTorch + `gigaam==0.1.0` (`v2_ctc`/`v2_rnnt`) with energy VAD default (ADR-0007). Owner asks whether migrating to **Silero VAD ONNX + GigaAM v4 E2E RNN-T INT8 + ORT CPU**, shared provider, centralized queue — without admin, GPU, Docker, or mandatory PyTorch — improves resources/size/ops without material quality loss.

Hypothesis must be **tested**, not assumed. Spike #46 ([PR #247](https://github.com/ca11mebaraka/jazz-scribe/pull/247), 2026-12-13) measured HF v3/v4 vs v2 on synthetic fixtures only.

## Decision Drivers

- CPU-only Windows 10/11 x64, ≤16 GB RAM, no admin (ADR-0004).
- Local processing; no audio/transcript exfiltration (`docs/privacy.md`).
- Honest metrics: measurement vs benchmark vs calculation vs hypothesis.
- Keep rollback to v2 until equivalence.
- Constraint: this Cloud Agent has **no** Windows PS 5.1 / Windows hardware.

## Considered Options

1. **Keep current stack** (GigaAM v2 PyTorch + energy VAD; Silero torch.hub opt-in).
2. **GigaAM v4 FP32 via ONNX Runtime** (official `to_onnx`; no INT8 yet).
3. **GigaAM v4 INT8 + ORT + Silero VAD ONNX** (owner target TO-BE).

## Decision Outcome

**Chosen for now: Option 1 remains production default (ADR-0007).**  
**Research stance: CONDITIONAL GO for official-export PoC (Stage 1 #253: FP32 export OK); Option 3 remains NO-GO for ship (WER/provenance). Product default stays Option 1.**

Stage 1 (#253) + task47; канон итогов: [`docs/design/ASR_STAGE1_OUTCOMES_RU.md`](../design/ASR_STAGE1_OUTCOMES_RU.md).

| Metric | Result | Class |
|--------|--------|-------|
| WER community INT8 vs FP32 | **+6,945 п.п.** — NFR ≤0.5 **FAIL** | **[измерение]** #253 |
| WER experimental ORT INT8 vs official FP32 | **+2,414 п.п.** — **FAIL** (UNTRUSTED) | **[измерение]** #253 |
| WER INT8 vs prod v2_rnnt | **~+14.9 п.п.** | **[измерение]** task47 |
| Official `to_onnx` FP32 | **OK** | **[измерение]** #253 |
| Official Sber INT8 | **SKIPPED** | **[измерение]** #253 |
| Isolated peak RSS community INT8 | **~495 MiB** — ≤1.5 GB **PASS** (Linux) | **[измерение]** #253 |
| Silero synth crosstalk | **OK** (8 cases) | **[измерение]** #253 |
| Windows NFR | **NOT RUN** | — |

Do **not** change `PROFILE_MODELS` / portable freeze / release notes in this ADR’s companion PR.

Revisit toward Option 3 **only if** gates in [`docs/design/ASR_MIGRATION_ASSESSMENT.md`](../design/ASR_MIGRATION_ASSESSMENT.md) are met (trusted INT8, WER, Windows packaging, queue, torch-free RU).

### Consequences

- Good: TO-BE + bench; isolated RSS shows RAM goal **plausible** for ORT INT8; RTF strong.
- Bad: community INT8 fails WER NFR vs FP32 and vs prod; dual-stack cost; system RAM ≤3 GB w/ Chromium unrealistic.
- Neutral: ADR-0007 untouched; ADR-0015 may revisit under ORT.

## Pros and Cons of the Options

### Option 1 — Current stack

- Good: Best synthetic WER in #46 (`v2_rnnt` 0.380); known portable pins (`torch==2.5.1`, `onnxruntime==1.17.3`); ffmpeg-free loader.
- Bad: PyTorch weight; RSS peaks ~3.5 GB in #46; Silero via torch.hub.
- Neutral: Longform pause-snap complexity (ADR-0015).

### Option 2 — v4 FP32 + ORT

- Good: Official ONNX export path (HF GigaAM-v4 ONNX section, retrieved 2026-12-13); path to drop torch.
- Bad: Unmeasured here; freeze churn; #46 HF FP32 already worse WER on synth.
- Neutral: Stepping stone to INT8.

### Option 3 — v4 INT8 + ORT + Silero ONNX

- Good: Aligns with owner direction; isolated RSS ~0.5 GB PASS ≤1.5 GB on Linux task47; Silero ONNX feasible; RTF strong; Silero can improve synth WER vs bare INT8 via trim (0.431 vs 0.529).
- Bad: community INT8 WER fails NFR vs FP32 (+6.9 п.п.) and vs prod (~+14.9 п.п.); Windows NOT RUN; DLP/provenance.
- Neutral: Shared provider + fair queue remain sound regardless of model gen.

## Links

- Assessment pack: `docs/design/ASR_*.md`, `docs/architecture/ASR_TARGET_ARCHITECTURE.md`
- Spike: PR #247; store `internal/task46-design-note-ru.md`
- Related: ADR-0004, ADR-0007, ADR-0008, ADR-0015, ADR-0016
- Upstream: https://huggingface.co/ai-sage/GigaAM-v4 ; https://github.com/salute-developers/GigaAM/ ; https://github.com/snakers4/silero-vad
