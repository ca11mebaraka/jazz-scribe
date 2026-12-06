# Long-concat WER gap — 2026-12-06

Question: why long WER ~0.107 vs per-clip ~0.072 (+3.5 pp) on looped SOVA, and can chunk/overlap / VAD / stitch fix ≥0.5 pp?

Host: 4 vCPU, GigaAM `v2_rnnt` + current polish/quiet-clip.  
Script: `scripts/analyze_sova_long_gap.py`.  
Slice: stratified SOVA **dev n=80**, looped concat **~300.6 s**, pause 400 ms (79 joints).

## 1. Headline numbers

| Path | WER | CER | Note |
|------|----:|----:|------|
| Unique per-clip (80) | 0.067 | — | same clips as robustness |
| Per-clip hyps joined to long ref | **0.067** | 0.022 | fair long-ref baseline |
| Long file, **chunk 20 / ov 0** (default) | **0.104** | 0.037 | Δ **+3.7 pp** vs joined clips |
| Long, chunk 15 / ov 1 | 0.117 | 0.050 | +1.3 pp vs default |
| Long, chunk 20 / ov 2 | 0.144 | 0.071 | +4.0 pp (overlap regresses) |
| Long, chunk 30 / ov 0 | 0.119 | 0.045 | clamps to ≤25 s; +1.5 pp |
| Energy-VAD spans → ASR → stitch | **0.563** | 0.456 | 299 spans / 148 nonempty — **much worse** |

**Promote (this folder, 2026-12-06 morning)?** No *fixed* chunk/VAD lever cleared ≥0.5 pp vs 20/0. Keep reading below.

**Follow-up (same day):** pause-snap ±1 s + **0.5 s** overlap **did** shrink the gap (sealed flat). See [`../pause-snap/`](../pause-snap/) and [ADR-0015](../../../adr/0015-gigaam-pause-snap-longform.md). Product defaults moved to 20 / 0.5 / snap1.

## 2. Where the edits are (chunk 20/0 vs joined ref)

Token ops on ~300 s: **sub 36 · ins 17 · del 9 · eq 552**.

| | del | ins | sub | share of errors |
|--|----:|----:|----:|----------------:|
| Near joint (±0.75 s) | 2 | 10 | 15 | **43.5%** |
| Far from joint | 7 | 7 | 21 | 56.5% |

- Substitutions dominate overall (not pure dropouts).
- Near pauses, **insertions are enriched** (10 near / 7 far) — typical of context bleed across a 20 s window that spans several short clips + silence, and of stitch/hallucination into pause edges.
- Deletions are mostly **not** joint-local (7 far / 2 near) — not a simple “lost word at cut” story.
- Boundary token-hit vs per-clip hyps: only **1/80** low-hit (`01149` already garbage short hyp).

So the +3.7 pp gap is a mix of (1) global alignment cost on one long string, (2) ~44% of errors clustered near clip pauses, (3) not recoverable by overlap stitch (overlap makes it worse).

## 3. chunk_s=30 crash (fixed)

GigaAM single-shot rejects windows >~25 s (`LONGFORM_SAMPLES=400_000`). Requesting `gigaam_chunk_s=30` used to raise `ValueError: Too long wav file`. Engine now **clamps** each window to ≤25 s (tests in `test_gigaam_defaults.py`). This is a stability fix, not a WER promote — clamped 30/0 still loses to 20/0.

## 4. VAD long-stream path

Cutting the long PCM with EnergyVad frames (299 spans) then ASR+text-stitch **collapses** quality (WER 0.56). Too many micro-spans / empty drops. **Do not** replace fixed chunking with this energy-span path for long offline files.

## 5. Nightly WER watch

Added frozen pin `evals/baselines/sova-gigaam-wer-watch.json` (GigaAM WER **0.052**, max 0.07 / Δ+0.015) and `scripts/check_sova_wer_watch.py`. Wired into `evals-nightly.yml` optional SOVA step (best-effort + `::error` annotation; step stays `continue-on-error`).

## 6. Verdict

| Lever | Change default? | Why |
|-------|:---------------:|-----|
| chunk 15/1, 20/2, 30/0 | **no** | all ≥ +1.3 pp vs 20/0 on 300 s |
| Energy-VAD span ASR | **no** | +46 pp WER |
| Clamp chunk ≤25 s | **yes** (ship) | prevents crash; WER unchanged vs intent |
| Long-gap “fix” via **large** overlap | **no** | overlap ≥1–2 s enriches near-joint ins/sub |
| Pause-snap ±1 s + **0.5 s** overlap | **yes** (later same day) | see [`../pause-snap/`](../pause-snap/); −1.16 pp @ ~20 min |

Raw: `report.json`. Reproduce:

```bash
python3 scripts/analyze_sova_long_gap.py --n-dev 80 --target-s 300 --skip-confirm
```
