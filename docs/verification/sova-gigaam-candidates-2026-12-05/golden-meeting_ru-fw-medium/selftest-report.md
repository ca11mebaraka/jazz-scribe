# Selftest report (offline)

- Started: 2026-12-05T19:12:29Z
- Ended: 2026-12-05T19:12:45Z
- Corpus: `meeting_ru`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.277778 |
| CER | 0.142415 |
| attribution_accuracy | 1.0 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.643219 |
| latency_to_final_ms p50/p95 | 2166.42 / 2657.69 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.25 (got 0.2778)

## Utterances

- `m1` WER=0.0 CER=0.0 aligned=True attr=True
- `m2` WER=0.5 CER=0.19607843137254902 aligned=True attr=True
- `m3` WER=0.1111111111111111 CER=0.0425531914893617 aligned=True attr=True
- `m4` WER=0.0 CER=0.0 aligned=True attr=True
- `m5` WER=0.5714285714285714 CER=0.38461538461538464 aligned=True attr=True
- `m6` WER=0.5454545454545454 CER=0.32558139534883723 aligned=True attr=True
- `m7` WER=0.0 CER=0.0 aligned=True attr=True
