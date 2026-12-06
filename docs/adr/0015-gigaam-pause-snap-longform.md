---
status: accepted
date: 2026-12-06
deciders:
  - ASR night shift / coordinator
consulted:
  - QA / evals
tags:
  - asr
  - gigaam
  - longform
  - vad
---

# ADR 0015: GigaAM pause-snap longform chunk defaults

## Context and Problem Statement

Portable GigaAM longform (>25 s) used fixed 20 s windows with **no overlap**. On looped SOVA concat (~20 min) that left a **+3.5–3.7 pp WER gap** vs per-clip joined hyps, with ~44 % of token errors near pause joints. Prior levers failed:

- Fixed overlap 2–5 s **regressed** long WER.
- Energy-VAD micro-span ASR collapsed (WER ~0.56).

Need a cut strategy that prefers silence near the nominal boundary, optionally with a **small** overlap + existing stitch dedupe, without hurting sealed short-clip WER (pin ≤0.052).

## Decision Drivers

- Sealed SOVA WER (n=80) must stay ≤ **0.052**.
- Long-form gap (looped concat) must **shrink** vs chunk 20/0.
- No pyannote / heavy diarization dependency.
- Windows must stay ≤ GigaAM single-shot limit (~25 s).

## Considered Options

1. Keep fixed 20 s / overlap 0 (status quo).
2. Pause-snap only (`pause_snap_s` ∈ {0.75, 1.5}, overlap 0).
3. **Pause-snap + small overlap** (0.5 s) + stitch word dedupe.
4. Larger overlap (≥1 s) with or without snap.
5. Replace chunking with Energy-VAD span ASR (already rejected).

## Decision Outcome

**Chosen: option 3.** Status: **accepted**.

Product defaults:

| Knob | Old | New |
|------|----:|----:|
| `gigaam_chunk_s` | 20 | **20** |
| `gigaam_chunk_overlap_s` | 0 | **0.5** |
| `gigaam_chunk_pause_snap_s` | 0 (n/a) | **1.0** |

Planner (`plan_longform_windows`) moves each nominal cut to the quietest ~30 ms frame within ±`pause_snap_s`, clamped so each window ≤ `_LONGFORM_SAMPLES`. Overlap advances the next start by `len−overlap`; `stitch_chunk_texts` drops duplicated edge words.

### Evidence (2026-12-06)

| Slice | Base 20/0 WER | Best (20 / 0.5 / snap1) | Sealed |
|-------|-------------:|------------------------:|-------:|
| Sealed n=80 | 0.0343 | 0.0343 (unchanged path) | ≤0.052 ✓ |
| Concat ~300 s | 0.0908 (gap +2.15 pp) | **0.0825** (gap +1.32 pp) | — |
| Concat ~1202 s | 0.1073 (gap +3.48 pp) | **0.0957** (gap +2.32 pp) | — |

Snap-only helps at ~20 min but less than the combined lever. `ov1`+snap still regresses.

### Consequences

- Positive: long-concat WER −1.16 pp at ~20 min; gap shrinks; sealed flat; opt-out still possible by setting snap/overlap to 0.
- Negative: gap not fully closed (~+2.3 pp remains); tiny extra ASR work from 0.5 s overlap.
- Follow-up: real customer long WAV; joint-local edit share re-measure; do **not** reintroduce large fixed overlap.

## Links

- Verification: `docs/verification/sova-asr-hillclimb-2026-12-05/pause-snap/`
- Prior long-gap diagnosis: `docs/verification/sova-asr-hillclimb-2026-12-05/long-gap/`
- Code: `src/jazz_scribe/asr/gigaam_engine.py`, `asr/config.py`
