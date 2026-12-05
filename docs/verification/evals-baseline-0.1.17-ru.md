# Baseline offline evals — v0.1.17 (T0–T2)

Дата: 2026-12-05 (Europe/Moscow).  
Релиз: [v0.1.17](https://github.com/ca11mebaraka/jazz-scribe/releases/tag/v0.1.17).  
Эпик: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Артефакты: `evals/runs/baseline-0.1.17-t0-t2/`, `evals/baselines/balanced-t0-t2-0.1.17.json`.

## Условия

| Параметр | Значение |
|----------|----------|
| Команда | `evals loop --max-tier 2 --no-perfect-hyp --asr faster_whisper --asr-profile balanced --asr-low-memory --analyze` |
| Хост | Linux cloud agent (CPU) |
| Модель | faster-whisper **medium** (low_memory fallback от balanced) |
| Аудио | packaged fixture WAV (`tts=fixture`) |
| Perfect-hyp | нет |

## Метрики по корпусам

| Corpus | Tier | Golden | WER | CER | RTF | peak RSS (MB) | latency p50/p95 (ms) | Pass |
|--------|------|--------|-----|-----|-----|---------------|----------------------|------|
| `smoke_ru` | 0 | да | 0.212 | 0.209 | 0.503 | 2069 | 2370 / 2523 | нет* |
| `meeting_ru` | 1 | да | 0.468 | 0.393 | 0.388 | 2069 | 2488 / 3249 | нет* |
| `hard_terms_ru` | 2 | нет | 1.000 | 1.000 | — | 1618 | ~4 / ~5 | нет** |

\* Пороги `config/selftest.toml` / evals tier defaults для quality-gate; baseline фиксирует факт, не требует green.  
\*\* Нет WAV в `fixtures/audio/hard_terms_ru` → fixture даёт тишину, пустые hyp (infra gap).

`evals/state.json`: `target_tier=0`, `streak_pass=0`, `last_run_id=evals-1796491258` (streak reset после fail golden).

## Hillclimb (один рычаг)

`evals hillclimb --lever glossary_hotwords --max-tier 1`  
Победитель не принят: improvement 0 (noisy WER ≈0.032); включение glossary ломает golden_ok. Дефолт заказчика не меняли.

## Выводы / дальше

1. Заморозить audio для `hard_terms_ru` (и при необходимости T3) — иначе T2 не информативен.
2. Nightly с `TYPESAFE_API_KEY` + `--jev` на синтетике.
3. Поднять quality/large или glossary только через hillclimb PR при значимом выигрыше на golden.
4. Повторить baseline на Windows portable zip после готовности release asset.
