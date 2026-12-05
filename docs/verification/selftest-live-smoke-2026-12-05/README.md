# Live selftest smoke_ru (measured)

Date: 2026-12-05 (Europe/Moscow). Host: cloud agent Linux (not customer Ryzen); ASR profile `balanced` (RAM fallback → Whisper `small`).

Command:

```bash
jazz-scribe.cmd selftest --mode live --corpus smoke_ru --asr-profile balanced --tts fixture
```

| Metric | Value |
|--------|-------|
| pass | True |
| WER | 0.060606 |
| CER | 0.055814 |
| attribution_accuracy | 1.0 |
| remote_max_rms | 0.21044 |
| total_wall_ms | 76252 (~76.3s) |
| playlist_audio_ms | 27124 |
| room_publish_capture_ms | 73687 |
| asr_ms | 2553 |

Stages: `{'chromium_ms': 2, 'tts_ms': 0, 'playlist_audio_ms': 24624, 'room_publish_capture_ms': 73687, 'asr_ms': 2553, 'score_ms': 8, 'total_wall_ms': 76252}`.

On Windows Ryzen 7 3700X expect similar room/publish (~70–90s warm with Chromium cached); first Chromium/model download is extra (estimate 1–5 min / model size).
