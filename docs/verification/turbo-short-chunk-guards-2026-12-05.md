# Turbo short-chunk guards (2026-12-05)

Issue: #27  
Environment: Linux CPU VM, no secrets, no meeting audio.

## What was checked

1. Profile resolve: `balanced`/`quality` → `large-v3-turbo`; `fast` → `small`.
2. Turbo decode: higher `min_speech_ms` / `min_chunk_s`, stricter `no_speech_threshold` + `compression_ratio_threshold`, VAD parameters.
3. Post-filter: blocklist + repetition detector drops subtitle-like / repeated junk; keeps normal RU meeting phrase.
4. Energy VAD with turbo `min_speech_ms` rejects 0.2 s blips and silence.
5. Engine path (mocked Whisper): sub-`min_chunk_s` audio never calls `transcribe`; hallucinated return text is emptied by post-filter.
6. Live smoke with faster-whisper `small` on 1 s silence + turbo thresholds → empty transcript (no caption junk).
7. `--asr-low-memory` selects `medium` instead of turbo.

## Note on turbo weight load

Full `large-v3-turbo` load was not forced in this VM run (≈5 GB RSS). Unit/mocked coverage + small-model silence smoke validate the guard rails; RAM fallback is covered by tests.

## Result

Guards behave as required for short segments / silence. Pytest suite green locally.
