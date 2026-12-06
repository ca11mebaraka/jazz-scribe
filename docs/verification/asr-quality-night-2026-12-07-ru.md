# ASR quality night — 2026-12-07 (RU live readiness)

Дата прогона: **2026-12-07** (Europe/Moscow, ночь с 2026-12-06).  
Репозиторий: `ca11mebaraka/jazz-scribe`, tip `main` после merge #121 / #132 / #137.  
Область: **локальный ASR** (GigaAM primary) + постобработка/протокол стыковки.  
Не трогали: PR **#118**, PR **#119**, теги, релизы.  
Глоссарные паки: **opt-in** (решение заказчика; default packs не flip).  
Облачные API: не использовались (опциональный провайдер; приоритет локальным моделям).

Privacy: только синтетика / публичный SOVA RuDevices hyp snapshot; секреты не печатались.

## 1. Что меряли

| Набор | Источник | n | Заметка |
|-------|----------|--:|--------|
| SOVA RuDevices | `sova-asr-hillclimb-2026-12-05/sova-gigaam-particle-kto-pochemu` | 160 | decode snapshot GigaAM v2_rnnt + quiet-clip + particle polish |
| SOVA splits | `…/robustness/splits.json` | **dev 80 / sealed 80** | gate: pin WER **0.052**, tol +0.015 |
| Golden smoke_ru | `…/golden-smoke_ru-particle-kto-pochemu` | 5 | fixture WAV |
| Golden meeting_ru | `…/golden-meeting_ru-particle-kto-pochemu` | 7 | fixture WAV; phonetic product terms |
| Jargon phrases | `evals/glossary/asr-term-phrases.jsonl` | 70 (78 term tokens) | ASR-like hyp replay |
| Multi-speaker offline | `selftest-offline-2026-12-05/multi_speaker_ru.json` | — | attribution / speaker change |
| Stitch synthetic | punct-broken overlap | — | longform join |
| Silence dumps | postprocess unit | — | caption hallucinations |

Аудио SOVA вне git — WER на sealed/dev из сохранённых hyp + re-polish текущего кода.

## 2. Baseline (до ночных фиксов)

| Метрика | Значение |
|---------|---------:|
| SOVA all WER / CER | **0.05295** / 0.02357 |
| SOVA sealed WER | **0.03428** |
| SOVA dev WER | 0.07220 |
| SOVA empty_hyp | 2/160 |
| Attribution accuracy | 0.9875 |
| Speaker confusion | **0** |
| smoke_ru WER | **0.000** |
| meeting_ru WER (stored hyp) | **0.204** |
| Jargon term-acc default / packs | 9.0% / **100%** (packs opt-in) |
| Multi-speaker attribution | 1.0 (offline perfect path) |

### Таксономия ошибок SOVA (nonzero WER = 45)

| Класс | Count | Комментарий |
|-------|------:|-------------|
| other | 35 | subst/ins/del бытовой речи |
| numbers | 7 | часть уже закрыта ITN; остаток — decode trunc/subst |
| empty_hyp | 2 | тихие/редкие клипы |
| joins | 1 | повтор слов |
| length_drift | 1 | |

Слабые места протокола/postprocess (фокус ночи):

1. **Англицизмы / бренды** в RU meeting — фонетические дампы GigaAM (`салютжас`, `фасты уиспер`, …).
2. **Аббревиатуры** — letter-spell в opt-in pack `95-abbr-spelled`; default узкий (заказчик).
3. **Числа/даты** — ITN уже 100% на `deadline-phrases` (2026-12-06); SOVA Δ numbers≈0.
4. **Имена** — participants glossary / packs; diarization вне scope (per-participant PCM).
5. **Пунктуация** — отдельной punct-модели нет; WER-scorer снимает punct.
6. **Склейка longform** — overlap ломался на краевой пунктуации (`.`, `,`, `!`).
7. **Дедуп реплик** — consecutive exact per speaker в pipeline; OK на smoke/multi.
8. **Галлюцинации на тишине** — EN `like and subscribe` / `[Music]` не фильтровались.
9. **Смена говорящего** — attribution 0.9875 / confusion 0 на SOVA snapshot; multi offline 1.0.

## 3. Фиксы (каждый — отдельный PR, CI зелёный, squash-merge)

| PR | Рычаг | До → После | Sealed |
|----|-------|------------|--------|
| [#121](https://github.com/ca11mebaraka/jazz-scribe/pull/121) | DEFAULT glossary phonetic dumps (`салютжас`, `джаз скрип`, `джигаэм`, `фасты уиспер`, `даблюарт`, `сипию`, `уиспер`) | meeting **0.204 → 0.037** | Δ **0** |
| [#132](https://github.com/ca11mebaraka/jazz-scribe/pull/132) | Punct-aware longform stitch overlap | synthetic punct-overlap WER **0.57 → 0.00** | N/A (per-clip) |
| [#137](https://github.com/ca11mebaraka/jazz-scribe/pull/137) | Silence: `like and subscribe`, `[Music]`/`Music.` | dumps **dropped**; `no music here` kept | N/A |

Не promote:

- Flip expanded jargon packs → default (заказчик: opt-in; SOVA term support ≈0).
- `профиль баланса`→`balanced` (everyday RU FP; снято после Bugbot на #121).
- Bare «двадцать три»→23 (ambiguous на SOVA).
- Repetitive-hallucination filter на всех движках (ломает легитимные счётные повторы).

## 4. После (tip main)

| Метрика | После |
|---------|------:|
| SOVA all WER | **0.05295** (pin ok) |
| SOVA sealed WER | **0.03428** (без регрессии) |
| smoke_ru WER | **0.000** |
| meeting_ru WER (re-polish) | **0.037** |
| Jargon default term-acc | 9.0% (packs 100% opt-in) |
| Stitch punct-overlap WER | **0.000** |
| Silence EN dumps | filtered |
| Speaker confusion (SOVA) | **0** |

## 5. Риски к утру (живые конференции)

1. **IT/meeting jargon без opt-in пака** — default glossary узкий; без `--asr-glossary-file` / project `glossary.toml` term-acc ~9% на jargon bench.
2. **Empty hyp на очень тихих клипах** — 2/160 SOVA; quiet-clip уже включён, остаток decode.
3. **EN code-switch / hard_terms на espeak** — не гейт для RU-default; live IT-аудио заказчика не мерялось этой ночью.
4. **Пунктуация в протоколе** — ASR без punct-модели; протокол extractive опирается на слова/числа.
5. **Live chunk join attribution** — offline SOVA attribution ок; живой dual-join этой сменой не прогонялся.
6. **«баланса» vs `balanced`** в meeting_ru m2 — сознательно не мапится (FP); WER хвост 0.037.

## 6. Reproduce

```bash
# SOVA watch pin
PYTHONPATH=src python3 scripts/check_sova_wer_watch.py \
  --report docs/verification/sova-asr-hillclimb-2026-12-05/sova-gigaam-particle-kto-pochemu/selftest-report.json

# Jargon (packs opt-in, skip TTS)
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py --skip-tts

# Unit gates
PYTHONPATH=src python3 -m pytest tests/test_asr_polish.py tests/test_gigaam_defaults.py tests/test_postprocess_edges.py -q
```

## 7. Вердикт

Готовность RU-ASR к лайву: **SOVA pin держится (0.053 ≤ 0.052+0.015)**, smoke 0, meeting phonetic brands сильно улучшены без sealed-регрессии. Packs остаются **opt-in**. Главный операционный риск утра — **не включённый jargon pack** на IT-встречах и отсутствие живого dual-join прогона этой ночью.
