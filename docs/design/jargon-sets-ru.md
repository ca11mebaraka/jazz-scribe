# Наборы жаргона / глоссария для RU-встреч

Дата: 2026-12-06 (Europe/Moscow).  
Статус: **opt-in packs + FP/ROC + suggest** (product default не расширяем).  
Опора: ADR-0008 polish, [`asr-quality-roadmap-ru.md`](asr-quality-roadmap-ru.md),  
замеры [`../verification/jargon-sets-ru-2026-12-05/`](../verification/jargon-sets-ru-2026-12-05/),  
[`../verification/jargon-fp-2026-12-06/`](../verification/jargon-fp-2026-12-06/).

## 1. Как сейчас устроено

| Механизм | Где | Движок | По умолчанию |
|----------|-----|--------|--------------|
| `DEFAULT_TERM_GLOSSARY` (~30 вариантов) | `src/jazz_scribe/asr/polish.py` | оба (post-ASR) | **ON** |
| `--asr-glossary-file` | CLI / packs under `config/glossaries/` | оба (post-ASR) | выкл. |
| `--asr-glossary TERM` | `initial_prompt` | **Whisper** | выкл. |
| `--asr-glossary-fuzzy` | Levenshtein post-pass | оба | **OFF** |
| `jazz-scribe glossary suggest` | локальный скан transcripts | — | CLI |

Порядок polish: exact → whole-word pack → optional fuzzy → numbers.

### Движки

- **Whisper:** prompt ≤40 канонов + post-replace. Hotwords API нет.  
- **GigaAM:** только post-replace (+ opt-in fuzzy). Hotwords нет.

## 2. Структура наборов

```
config/glossaries/
  manifest.toml
  builtin/
    00-core.toml … 10-it-infra … 15-loan-inflections
    20-dev … 25-tools-services … 30-data-ml … 40-agile
    50-product … 60-finance … 65-legal … 70-sber-jazz
    80-roles … 90-anglicisms … 95-abbr-spelled … 99-numbers-units
  eval/
    replace-pairs.jsonl
    neutral-ru.txt          # SOVA CC BY 4.0 + Pushkin PD + fixtures
```

Слои: `builtin` < `project` < `meeting` (выше слой побеждает при том же variant).  
Склонения: `jazz_scribe.asr.glossary_inflect` — эвристика для заимствований (`докер/докеры/докере`).  
В pack `15-loan-inflections` склонения мапятся на **бренд** (Docker), не на лемму русских процессных слов (запрет `релиза`→`релиз` — ломает грамматику).

## 3. False positives (2026-12-06)

Скрипт: `scripts/measure_glossary_fp_and_fuzzy_roc.py`.  
Strict-нейтраль (~5 к символов): SOVA refs (CC BY 4.0) + Пушкин (PD) + smoke/noise.

| Результат | Значение |
|-----------|----------|
| Strict exact+fuzzy hits (все packs) | **2** — оба `салют джаз`→`СалютДжаз` в smoke (ожидаемо) |
| SOVA + Pushkin alone | **0** |
| Снятые омонимы | `куда`≠CUDA; `пилот`≠pivot (fuzzy off); `кластер винограда`; lemma-strip `релиза` |

Golden protocol transcripts содержат намеренный жаргон — hits там **explainable**, не FP.

## 4. Fuzzy ROC — рекомендованные пороги

Синтетика: 240 однобуквенных мутаций вариантов (GigaAM/Whisper-ish).  
Нейтраль для FP: strict corpus выше.

| max_distance | min_token_len | translit | TP rate | FP neutral | Вывод |
|-------------:|--------------:|:--------:|--------:|-----------:|-------|
| **1** | **5** | **on** | **0.77** | **0** | **рекомендуем** |
| 1 | 6 | on | 0.62 | 0 | безопаснее, меньше TP |
| 2 | 5 | on | выше TP | риск FP | не default |

Константы: `FUZZY_RECOMMENDED_*` в `glossary_packs.py`. Fuzzy по-прежнему **opt-in**.

## 5. Обогащение: `glossary suggest`

```bash
jazz-scribe glossary suggest path/to/transcripts_or_protocols \
  --asr-glossary-file config/glossaries/manifest.toml \
  --format json --out candidates.json
```

- Только локальные файлы (txt/md/json/jsonl); **без сети**.  
- Кандидаты: повторяющиеся неизвестные токены, латиница, mixed script, «loanword shape».  
- Стоп-слова и уже известный glossary исключаются.  
- Выход — на ревью человека → project pack.

## 6. Размер черновика

~**750+ entries** после tools/legal/roles/inflections (opt-in).  
Product default glossary **не** расширен.

Включение:

```bash
jazz-scribe live ... --asr-glossary-file config/glossaries/manifest.toml
jazz-scribe live ... --asr-glossary-file config/glossaries/manifest.toml --asr-glossary-fuzzy
```

## 7. План наполнения

| Приоритет | Источник | Куда |
|-----------|----------|------|
| P0 | FP/ROC + replace-pairs | builtin + eval |
| P1 | `glossary suggest` по протоколам заказчика | project layer |
| P1 | Список терминов команды | project TOML |
| P2 | Nightly eval ошибки | builtin |
| P3 | Реальные IT WAV | новый corpus |

## 8. Решение заказчику

1. Default не трогаем.  
2. Пилот: `--asr-glossary-file config/glossaries/manifest.toml`.  
3. Fuzzy — только с порогами выше; не глобально.  
4. Свои термины — через `glossary suggest` + ручное ревью.  
5. Promote builtin → default только после реальных IT WAV + SOVA gate.

## 9. Per-project / user слои (2026-12-06)

Приоритет вариантов: **meeting > project > user > builtin**.

| Источник | Как подключается |
|----------|------------------|
| Builtin packs | `--glossary-file` / `--asr-glossary-file` → manifest |
| User | `~/.config/jazz-scribe/glossary.toml` или `JAZZ_SCRIBE_USER_GLOSSARY` |
| Project / meeting | `glossary.toml` в каталоге проекта или встречи |
| Explicit | `--glossary-file` / env `JAZZ_SCRIBE_GLOSSARY_FILE` / `JAZZ_GLOSSARY_FILE` |

Конфликт одного variant→два canon **внутри слоя** → `GlossaryValidationError` с понятным текстом.  
Между слоями — побеждает более высокий; conflict list в `resolve_layered_glossary().conflicts`.

## 10. Имена участников

`--participants` / `--participants-file` / `participants.json` → динамический pack `category=person`.  
Только полные ФИО в падежах (без голой фамилии — иначе cascade).  
Диминутивы (`Ваня`) — только явный alias ≥5 символов.

## 11. Аббревиатуры и числа

Hyphen spoken forms: `эс-эл-эй`→SLA, `ку-эй`→QA, `си-ай-си-ди`→CI/CD.  
IT numbers: `ноль один двадцать два`→`0.1.22`, RAM sizes, годы.  
Диагностика: `jazz-scribe glossary explain <текст>`.

## 12. Бенчмарк (offline term recall)

Скрипт: `scripts/measure_glossary_term_recall.py` → `docs/verification/jargon-bench-2026-12-05/`.  
Трек: [`evals/glossary/`](../../evals/glossary/README.md).

| Mode | Term recall | Hits | Mean token-ER proxy |
|------|------------:|-----:|--------------------:|
| `off` | 0% | 0/8 | 0.218 |
| `default` | 25% | 2/8 | 0.411 |
| `packs+names` | **100%** | 8/8 | 0.770 |

Neutral SOVA/Pushkin (numbers off) changed by packs: **False** (ожидаемо).  
Это **не** engine WER: текстовая прокси на синтетике + term recall.

## 13. ASR-like term bench (2026-12-06)

Скрипт: `scripts/measure_glossary_asr_terms.py` →  
[`../verification/glossary-asr-terms-2026-12-06/`](../verification/glossary-asr-terms-2026-12-06/).  
Корпус: `evals/glossary/asr-term-phrases.jsonl` (n=70).

| Track | Finding |
|-------|---------|
| ASR-like hyps (phonetic → polish) | packs_exact term-acc **100%** vs default **~9%** (Δ **+91pp**); packs WER↓ |
| espeak→GigaAM | term-acc **0%** all modes — robotic TTS collapses jargon; glossary cannot invent missing tokens |
| SOVA re-polish gate | packs WER **unchanged** vs default (0.05598); pin 0.052 watch not reddened by packs |

**Product default:** still **not** expanded (opt-in packs). Gate *allows* a flip; design keeps default narrow.
