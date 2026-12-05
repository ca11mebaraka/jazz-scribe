# Baseline offline evals — v0.1.17 (T0–T2)

Дата: 2026-12-05 (Europe/Moscow), пересчёт после упаковки WAV.  
Релиз: [v0.1.17](https://github.com/ca11mebaraka/jazz-scribe/releases/tag/v0.1.17).  
Эпик: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Артефакты: `evals/baselines/balanced-t0-t2-0.1.17.json`, run `evals-1796491577`.

## Условия

| Параметр | Значение |
|----------|----------|
| Команда | `evals loop --max-tier 2 --no-perfect-hyp --asr faster_whisper --asr-profile balanced --asr-low-memory --analyze` |
| Хост | Linux cloud agent (CPU) |
| Модель | faster-whisper **medium** (`--asr-low-memory`) |
| Аудио | packaged fixture WAV 16 kHz mono |
| Генерация недостающего | `python -m jazz_scribe.selftest.tts_cli --corpus … --provider espeak-ng` (`hard_terms_ru` −s 130; `fast_speech_ru` −s 220) |

## Метрики по корпусам

| Corpus | Tier | Golden | WER | CER | RTF | peak RSS (MB) | Pass |
|--------|------|--------|-----|-----|-----|---------------|------|
| `smoke_ru` | 0 | да | 0.182 | 0.149 | 0.49 | ~3293 | **да** |
| `meeting_ru` | 1 | да | 0.484 | 0.420 | 0.34 | ~3293 | нет |
| `hard_terms_ru` | 2 | нет | 0.940 | 0.931 | 1.05 | ~3293 | нет |

`hard_terms_ru` больше не «тишина»: WAV с энергией упакованы (~1.1 MiB). Высокий WER — жаргон/EN + synthetic TTS; Whisper postprocess часто обнуляет сегменты с высоким `no_speech_prob` (в прогоне nonempty hyp 1/5). Это качество модели/TTS, не infra gap.

Также упакован `fast_speech_ru` (T3, ~0.66 MiB) для следующих прогонов; в T0–T2 baseline не входил.

`evals/state.json`: `target_tier=0`, `streak_pass=1` (smoke pass), `last_run_id=evals-1796491577`.

## Размер фикстур audio

Все корпуса вместе ≈ **4.3 MiB** WAV (разумный размер для git).

## Дальше

1. Nightly / local deep с `--jev` при ключе.
2. Улучшение T2: glossary/initial_prompt или лучший TTS (piper) через hillclimb PR.
3. Hotfix zip **не обязателен** для git/CI; нужен только если заказчику срочно нужен portable zip с T2 audio — тогда отдельный 0.1.18.
