# Offline selftest eval (2026-12-05, Europe/Moscow)

`jazz-scribe selftest --mode offline --perfect-hyp` (no room, no secrets).

| Corpus | Profile | Pass | WER | CER | Attribution |
|--------|---------|------|-----|-----|-------------|
| smoke_ru | balanced | yes | 0 | 0 | 1.0 |
| meeting_ru | quality | yes | 0 | 0 | 1.0 |
| multi_speaker_ru | balanced | yes | 0 | 0 | 1.0 |

Perfect-hyp validates scorer, thresholds, multi-speaker attribution, and reports.
Live room energy/latency: `jazz-scribe selftest --mode live` (needs `JAZZ_SDK_KEY`).
