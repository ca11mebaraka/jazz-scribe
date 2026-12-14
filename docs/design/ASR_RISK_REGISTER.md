# ASR Migration Risk Register

**Status:** research (задача #47).  
**Date:** 2026-12-13 (Europe/Moscow).  
Severity: H/M/L. Likelihood: H/M/L. Class of evidence for trigger.

| ID | Risk | Sev | Lik | Trigger evidence | Mitigation | Residual |
|----|------|-----|-----|------------------|------------|----------|
| R-WER | v4 INT8 WER worse than prod / FP32 | H | H | ΔWER INT8−FP32 **+6.9 п.п.**; INT8−prod **~+14.9 п.п.** **[измерение]** task47; разбор гейта [#251](https://github.com/ca11mebaraka/jazz-scribe/issues/251) [`ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md`](ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md) | Keep v2 default; trusted export + WER gates | M |
| R-INT8 | Untrusted / non-reproducible INT8 weights | H | H | community `istupakov/…`; official export SKIPPED **[измерение]** | Official `to_onnx` + own quant; SHA256; reject Hub INT8 as sole source | L if process followed |
| R-RAM-METHOD | Confusing accumulated vs isolated RSS | M | H | ~4.8 GB matrix vs ~0.5 GB isolated INT8 **[измерение]** | NFR only via fresh-process RSS; document both | L after docs fix |
| R-TORCH | Cannot drop PyTorch (Whisper/GigaAM/Silero leftovers) | H | M | Silero torch.hub AS-IS `vad.py:40-71` **[измерение]** | ONNX Silero; ORT ASR; CT2 Whisper remains | M |
| R-FREEZE | portable-constraints / fingerprint / O4 break | H | H | `path-size-v1` `runtime_fingerprint.py:22` **[док]** | New etalon freeze; logic lineage | M |
| R-NUMPY | numpy2 vs ORT 1.17 ABI | H | H | #247 numpy2 broke ORT 1.17 **[измерение]** | Align ORT 1.23+ with numpy2 **or** stay pinned | M |
| R-DLP | HF/`trust_remote_code`/git blocked on corp laptop | H | M | Design note §5.6; privacy local-only | Vendor ONNX into `models/` offline; no Hub at runtime | M |
| R-QUEUE | Overflow silent audio loss | H | M | `max_queued_audio_seconds` drops oldest `pipeline.py:172-173` **[измерение]** | Fair queue + visible defer; never silent | L after redesign |
| R-STATE | VAD/ASR state crosstalk between participants | H | M | Silero recurrent #570 **[док]** | Per-stream state; tests | L |
| R-THREAD | ORT oversubscription (multi-session × intra-op) | M | M | Discussion #570; owner §7 | Cap total threads; Eco default | M |
| R-WIN | Windows NFR unknown | H | H | No PS 5.1 / Win HW here **NOT RUN** | Mandatory Win laptop spike before GO | H until done |
| R-STREAM | v4 streaming adapter effort underestimated | M | M | #247 streaming not measured | Defer streaming; batch ORT first | M |
| R-SIZE | Distro >500 MB ASR budget | M | H | torch+449 MiB today **[бенчмарк]** | INT8 measure; optional Whisper slim SKU | M |
| R-NFR | System RAM ≤3 GB impossible with Chromium | H | H | architecture + task29 **[бенчмарк]** | Revise NFR to tree-aware budgets | Accept or redesign UI host |
| R-LIC | License/SBOM gaps for new deps | M | L | Need pin audit | Legal checklist Stage6 | L |
| R-SEC | Supply chain ONNX/runtime CVEs | M | M | ORT bump surface | Pin + SBOM + update channel | M |

## Blockers (hard)

1. Community INT8 fails **WER** gates (Δ vs FP32 +6.9 п.п.; vs prod ~+14.9 п.п.) — RAM NFR on isolated Linux **PASS** (~502 MiB), do not treat ~4.8 GB as blocker.  
2. No Windows packaging / 16 GB laptop NFR run (**NOT RUN**).  
3. No **approved** INT8 artifact provenance (official `to_onnx` SKIPPED; community only).

## Accepted for research phase

Proceed with docs + isolated spikes under CONDITIONAL GO; **no** default migration.
