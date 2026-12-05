# Selftest report (offline)

- Started: 2026-12-05T19:12:50Z
- Ended: 2026-12-05T19:13:05Z
- Corpus: `hard_terms_ru`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 1.0 |
| CER | 1.0 |
| attribution_accuracy | 0.0 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.953888 |
| latency_to_final_ms p50/p95 | 3266.28 / 3707.16 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.35 (got 1.0000)
- cer>0.2 (got 1.0000)
- attribution_accuracy<0.95 (got 0.0000)

## Utterances

- `h1` WER=1.0 CER=1.0 aligned=False attr=False
- `h2` WER=1.0 CER=1.0 aligned=False attr=False
- `h3` WER=1.0 CER=1.0 aligned=False attr=False
- `h4` WER=1.0 CER=1.0 aligned=False attr=False
- `h5` WER=1.0 CER=1.0 aligned=False attr=False
