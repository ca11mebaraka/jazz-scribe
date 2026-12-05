# Selftest report (offline)

- Started: 2026-12-05T19:12:13Z
- Ended: 2026-12-05T19:12:23Z
- Corpus: `smoke_ru`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.28125 |
| CER | 0.271845 |
| attribution_accuracy | 0.8 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.909576 |
| latency_to_final_ms p50/p95 | 2057.78 / 2192.14 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- cer>0.2 (got 0.2718)
- attribution_accuracy<0.95 (got 0.8000)

## Utterances

- `s1` WER=1.0 CER=1.0 aligned=False attr=False
- `s2` WER=0.125 CER=0.08695652173913043 aligned=True attr=True
- `s3` WER=0.42857142857142855 CER=0.39215686274509803 aligned=True attr=True
- `s4` WER=0.0 CER=0.0 aligned=True attr=True
- `s5` WER=0.0 CER=0.0 aligned=True attr=True
