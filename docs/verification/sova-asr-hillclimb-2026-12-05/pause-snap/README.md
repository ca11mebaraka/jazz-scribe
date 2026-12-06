# Pause-snap longform chunks — 2026-12-06

Question: can VAD pause-snapped chunk cuts (±radius around nominal 20 s boundary) plus a small overlap + stitch dedupe shrink the long-concat WER gap without hurting sealed short-clip WER?

Host: GigaAM `v2_rnnt` + current polish/quiet-clip.  
Scripts: `scripts/measure_sova_pause_snap.py`, confirm helper in-session.  
Slice: stratified SOVA **dev n=80** / **sealed n=80**.

## Gates

| Gate | Threshold | Result |
|------|-----------|--------|
| Sealed WER | ≤ **0.052** | **0.0343** (pass; short clips ignore longform knobs) |
| Long-form gap shrinks vs chunk 20/0 | gap↓ | **yes** (300 s and ~20 min) |

## 1. Sealed n=80 (short clips)

| Config | WER | CER |
|--------|----:|----:|
| chunk20 / ov0 / snap0 | **0.0343** | 0.0129 |
| chunk20 / ov0 / snap0.75 | **0.0343** | 0.0129 |

Identical — as expected (utterances ≪ 25 s never enter the longform planner).

## 2. Looped concat ~300 s (dev n=80)

Per-clip joined WER **0.0693**. Duration **300.1 s**.

| Config | WER | CER | gap vs per-clip |
|--------|----:|----:|----------------:|
| **chunk20 / ov0 / snap0** (old default) | **0.0908** | 0.0378 | **+2.15 pp** |
| chunk20 / ov0 / snap0.75 | 0.0908 | 0.0318 | +2.15 pp |
| chunk20 / ov0 / snap1.5 | 0.0908 | 0.0318 | +2.15 pp |
| **chunk20 / ov0.5 / snap1** | **0.0825** | **0.0265** | **+1.32 pp** |
| chunk20 / ov1 / snap0.75 | 0.1073 | 0.0495 | +3.80 pp |

Pause-snap alone is WER-flat at 300 s (CER improves). **0.5 s overlap + ±1 s snap** wins (−0.83 pp WER, gap −0.83 pp). Larger overlap (1 s) still regresses.

## 3. Confirm ~20 min (1201.7 s)

Per-clip joined WER **0.0725**.

| Config | WER | CER | gap vs per-clip |
|--------|----:|----:|----------------:|
| chunk20 / ov0 / snap0 | **0.1073** | 0.0398 | **+3.48 pp** |
| chunk20 / ov0 / snap0.75 | 0.1003 | 0.0369 | +2.78 pp |
| chunk20 / ov0 / snap1.5 | 0.0974 | 0.0354 | +2.49 pp |
| **chunk20 / ov0.5 / snap1** | **0.0957** | **0.0360** | **+2.32 pp** |

Δ vs old default at 20 min: **−1.16 pp WER**, gap **3.48 → 2.32 pp** (−1.16 pp). Snap-only also helps at this length; combined lever remains best.

## 4. Promote?

**Yes.** Product defaults → `gigaam_chunk_s=20`, `gigaam_chunk_overlap_s=0.5`, `gigaam_chunk_pause_snap_s=1.0`.

Not a full close of the long-form gap (still ~+2.3 pp vs per-clip joined), but a clear, sealed-safe shrink. Prior finding that **large** fixed overlap regresses still holds (`ov1`); small overlap with pause-aligned cuts is different.

## 5. Raw

- `report.json` — sealed + 300 s sweep  
- `confirm-1200.json` — ~20 min confirm  

```bash
python3 scripts/measure_sova_pause_snap.py --n-dev 80 --n-sealed 80 --target-s 300 --skip-confirm
# confirm winner at ~20 min separately (see confirm-1200.json)
```
