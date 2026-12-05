# Selftest report (live)

- Started: 2026-12-05T12:50:11Z
- Ended: 2026-12-05T12:51:28Z
- Corpus: `smoke_ru`
- ASR: `faster_whisper/balanced` / profile `balanced`
- TTS: `fixture`
- Pass: **True**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.060606 |
| CER | 0.055814 |
| attribution_accuracy | 1.0 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.21044 |
| latency_to_final_ms p50/p95 | 6149.0 / 6149.0 |
| total_wall_ms | 76252 |
| playlist_audio_ms | 27124 |

## Stage timings (ms)

| Stage | ms |
|-------|----|
| chromium_ms | 2 |
| tts_ms | 0 |
| playlist_audio_ms | 24624 |
| room_publish_capture_ms | 73687 |
| asr_ms | 2553 |
| score_ms | 8 |
| total_wall_ms | 76252 |

## Utterances

- `s1` WER=0.4 CER=0.5 aligned=None attr=True
- `s2` WER=0.75 CER=1.0217391304347827 aligned=None attr=True
- `s3` WER=1.0 CER=1.0 aligned=None attr=False
- `s4` WER=0.5 CER=0.4222222222222222 aligned=None attr=True
- `s5` WER=0.0 CER=0.0 aligned=None attr=True
