# ASR Migration Roadmap

**Status:** research (задача #47; Stage 1 spike Issue [#251](https://github.com/ca11mebaraka/jazz-scribe/issues/251)). **Do not start production migration** until owner lifts CONDITIONAL GO gates.  
**Date:** 2026-12-13; Stage 1 sync **2026-12-14** (Europe/Moscow).  
Effort = **[гипотеза]** чел.-ч (optimistic / likely / pessimistic).  
**Product default:** GigaAM v2 — unchanged.

## Stages 0–7

| Stage | Name | Work packages | Done when | O/L/P | Status (2026-12-14) |
|------:|------|---------------|-----------|------:|---------------------|
| 0 | Baseline | Freeze AS-IS metrics (#247 C0); document queue/VAD behavior | Signed baseline table | 4/8/12 | **done** (task47/48 docs) |
| 1 | Technical Spike | Silero ONNX; v4 `to_onnx`; INT8 recipe; ORT CPU Win+Linux; thread profiles | Bench plan C1–C4 data or BLOCKED; гейт A на **trusted** INT8 | 16/28/48 | **measurements complete / gate FAIL** (#251/#253): official FP32 `to_onnx` **OK**; official INT8 **SKIPPED**; ΔWER community **+6,945** / experimental ORT **+2,414** п.п. **FAIL**; Silero synth OK; Win **NOT RUN**. Итоги [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md). Default v2 unchanged |
| 2 | ASR Provider | New engine behind `AsrEngine`; dual-load with v2; no default flip | Unit tests + offline parity harness | 20/32/48 |
| 3 | Audio Pipeline | Per-stream Silero state; segment builder; fair queue contract | Integration tests synthetic multi-stream | 16/28/40 |
| 4 | Performance Eng. | Eco/Balanced/Performance; backpressure; RSS caps | Resource model validated on Win laptop | 12/24/40 |
| 5 | Regression | selftest offline/live synthetic; SOVA only if privacy allows | Gates green or waived | 12/20/32 |
| 6 | Distribution | New freeze; no torch RU path; fingerprint; SBOM; SHA256 models | `package-windows` + O4 | 16/28/48 |
| 7 | Production Readiness | Feature flag; runbook; rollback drill; 8 h soak | Owner GO for default | 12/20/32 |

**Critical path:** Stage1 INT8 trust → Stage2 provider → Stage6 packaging → Stage7.  
**Parallelism:** Silero spike ∥ ONNX export; docs already in this PR.

**Rollback:** keep `GigaAMEngine` v2 + ADR-0007 defaults until Stage7; CLI flag for new provider; never delete AS-IS until equivalence.

## Competencies

Python ASR, ORT quantization, Windows portable packaging, evals/selftest, security/SBOM review.

## Cumulative vs AS-IS

| Effect | Expectation | Class |
|--------|-------------|-------|
| Ops complexity | Lower if torch removed; higher during dual-stack | **[гипотеза]** |
| Distro size | Down if torch dropped and INT8 ≪ 449 MiB | **[гипотеза]** / **BLOCKED** |
| Quality | Risk of WER regression (#46 synth) | **[измерение]** risk |
| Effort to ship | ~80 / 140 / 240 чел.-ч | **[гипотеза]** sum stages |

## Exit criteria for «migrate default»

All CONDITIONAL GO bullets in [`ASR_MIGRATION_ASSESSMENT.md`](ASR_MIGRATION_ASSESSMENT.md) Executive Summary.
