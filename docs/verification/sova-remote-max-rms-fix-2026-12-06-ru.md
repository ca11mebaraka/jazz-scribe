# Fix: SOVA `remote_max_rms=0` при реальном аудио (2026-12-06)

## Симптом

QA regression vs v0.1.21 (`docs/verification/qa-regression-vs-0.1.21-2026-12-06-ru.md`):  
SOVA80 GigaAM на **main и v0.1.21** — `failed_checks: remote_max_rms<0.01 (got 0.00000)`, при этом WER/RTF нормальные (речь реально декодировалась).

## Причина

1. CLI offline selftest по умолчанию ставит `--tts silence` (`cli.py`: `tts_provider_name=args.tts or "silence"`).
2. `run_offline_eval` при `tts_provider_name == "silence"` **всегда** писал `remote_max_rms = 0.0`, даже когда utterance брал **on-disk SOVA WAV** и TTS не вызывался.
3. С `--require-audio` гейт `min_remote_max_rms=0.01` закономерно валил прогон. Это маскировало pass/fail корпуса.

`wav_max_rms` на SOVA-файлах в порядке (peak ≫ 0.01); баг был в метрике, не в фикстуре/аудио.

## Исправление

`selftest/offline.py`: всегда считать `remote_max_rms` по фактическому WAV, поданному в ASR.  
Silence TTS по-прежнему даёт ~0 (синтез тишины), без отдельной ветки по имени провайдера.

Тест: `test_offline_real_wav_rms_not_zeroed_by_silence_tts_name`.
