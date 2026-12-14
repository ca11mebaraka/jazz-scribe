# ASR Migration Risk Register

**Status:** research (задача #47).  
**Date:** 2026-12-13; Stage 1 sync **2026-12-14** (Europe/Moscow).  
Severity: H/M/L. Likelihood: H/M/L. Class of evidence for trigger.

| ID | Risk | Sev | Lik | Trigger evidence | Mitigation | Residual |
|----|------|-----|-----|------------------|------------|----------|
| R-WER | v4 INT8 WER worse than prod / FP32 | H | H | Stage1 #253: community ΔWER **+6,945** п.п.; experimental ORT **+2,414** п.п. **FAIL**; vs prod **~+14.9** **[измерение]**; [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md) | Keep v2 default; no ship without trusted INT8 + gate | H until trusted INT8 PASS |
| R-INT8 | Untrusted / non-reproducible INT8 weights | H | H | community Hub INT8; official Sber INT8 **SKIPPED**; experimental ORT dynamic **UNTRUSTED** (#253) | Wait for Sber recipe / calibrated PTQ; SHA256; reject Hub INT8 as sole source | H (no trusted path yet) |
| R-RAM-METHOD | Confusing accumulated vs isolated RSS | M | H | ~4.8 GB matrix vs ~0.5 GB isolated INT8 **[измерение]** | NFR only via fresh-process RSS; document both | L after docs fix |
| R-TORCH | Cannot drop PyTorch (Whisper/GigaAM/Silero leftovers) | H | M | Silero torch.hub AS-IS `vad.py:40-71` **[измерение]** | ONNX Silero; ORT ASR; CT2 Whisper remains | M |
| R-FREEZE | portable-constraints / fingerprint / O4 break | H | H | `path-size-v1` `runtime_fingerprint.py:22` **[док]** | New etalon freeze; logic lineage | M |
| R-NUMPY | numpy2 vs ORT 1.17 ABI | H | H | #247 numpy2 broke ORT 1.17 **[измерение]** | Align ORT 1.23+ with numpy2 **or** stay pinned | M |
| R-DLP | HF/`trust_remote_code`/git blocked on corp laptop | H | M | Design note §5.6; privacy local-only | Vendor ONNX into `models/` offline; no Hub at runtime | M |
| R-QUEUE | Overflow silent audio loss | H | M | `max_queued_audio_seconds` drops oldest `pipeline.py:172-173` **[измерение]** | Fair queue + visible defer; never silent | L after redesign |
| R-STATE | VAD/ASR state crosstalk between participants | H | M | Synth crosstalk #253 **OK** (8); real meetings **NOT RUN** | Per-stream state; keep tests; field verify | M until field |
| R-THREAD | ORT oversubscription (multi-session × intra-op) | M | M | Discussion #570; owner §7 | Cap total threads; Eco default | M |
| R-WIN | Windows NFR unknown | H | H | No PS 5.1 / Win HW here **NOT RUN** | Mandatory Win laptop spike before GO | H until done |
| R-STREAM | v4 streaming adapter effort underestimated | M | M | #247 streaming not measured | Defer streaming; batch ORT first | M |
| R-SIZE | Distro >500 MB ASR budget | M | H | torch+449 MiB today **[бенчмарк]** | INT8 measure; optional Whisper slim SKU | M |
| R-NFR | System RAM ≤3 GB impossible with Chromium | H | H | architecture + task29 **[бенчмарк]** | Revise NFR to tree-aware budgets | Accept or redesign UI host |
| R-LIC | License/SBOM gaps for new deps | M | L | Need pin audit | Legal checklist Stage6 | L |
| R-SEC | Supply chain ONNX/runtime CVEs | M | M | ORT bump surface | Pin + SBOM + update channel | M |

## Blockers (hard)

1. All available INT8 paths fail **WER** gate A: community **+6,945** п.п.; experimental ORT **+2,414** п.п. (#253). Vs prod ~+14.9 п.п. remains. Isolated Linux INT8 RSS PASS; ~4.8 GB accumulated — not NFR.  
2. No Windows packaging / 16 GB laptop NFR run (**NOT RUN**; launcher in #253).  
3. No **approved** INT8 provenance: official FP32 export **OK**, but Sber INT8 recipe **SKIPPED**; experimental quant **UNTRUSTED**.

## Accepted for research phase

Proceed with docs + isolated spikes under CONDITIONAL GO; **no** default migration.
