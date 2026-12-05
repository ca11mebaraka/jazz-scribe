# Наборы жаргона / глоссария для RU-встреч

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **черновик packs + дизайн** (opt-in; product default не меняем).  
Опора: ADR-0008 polish, [`asr-quality-roadmap-ru.md`](asr-quality-roadmap-ru.md),  
[`asr-polish-0.1.19-ru.md`](../verification/asr-polish-0.1.19-ru.md),  
[`sova-rudevices-baseline-ru.md`](../verification/sova-rudevices-baseline-ru.md),  
замеры [`../verification/jargon-sets-ru-2026-12-05/`](../verification/jargon-sets-ru-2026-12-05/).

## 1. Как сейчас устроено

| Механизм | Где | Движок | По умолчанию |
|----------|-----|--------|--------------|
| `DEFAULT_TERM_GLOSSARY` (~30 вариантов) | `src/jazz_scribe/asr/polish.py` | оба (post-ASR) | **ON** |
| `--asr-glossary-file` | CLI / `AsrConfig.polish_glossary_path` | оба (post-ASR) | выкл. |
| `--asr-glossary TERM` | `resolve_decode_options` → `initial_prompt` | **только Whisper** | выкл. |
| Hotwords API | — | Whisper/GigaAM | **нет** (GigaAM hotwords не поддерживает) |
| Fuzzy / Левенштейн | `glossary_packs.apply_glossary_fuzzy` | оба (post) | **OFF** (`--asr-glossary-fuzzy`) |

Порядок polish: exact glossary → whole-word pack entries → optional fuzzy → numbers.  
`raw_text` сохраняет сырой ASR; `text` — после polish.

### Выводы по движкам

1. **Whisper (faster-whisper):**  
   - `initial_prompt` + список терминов (`--asr-glossary`) — мягкий bias, лимит ~224 токенов; на практике держать **≤40** канонов (`whisper_prompt_terms`).  
   - Post-replace (тот же glossary) закрывает устойчивые опечатки (`фаспорта`→`faster-whisper`), которые prompt не гарантирует.  
   - Отдельного hotwords API в нашем движке нет.

2. **GigaAM:**  
   - Нет prompt/hotwords → **только post-replace**.  
   - Exact map обязателен; fuzzy (Левенштейн + лёгкая транслит-нормализация) — opt-in для длинных токенов (`fuzzy=true`, `min_token_len≥5`).

3. **SOVA / hard_terms:**  
   - На разговорной SOVA polish безопасен (medium улучшается; GigaAM нейтрален).  
   - Synthetic `hard_terms_ru` на TTS даёт пустые/мусорные hyp — плохой единственный gate для жаргона; нужен text-eval pairs + реальные IT WAV позже.

## 2. Структура наборов

```
config/glossaries/
  manifest.toml          # слой builtin, список packs
  README.md
  builtin/
    00-core.toml         # зеркало product default
    10-it-infra.toml
    20-dev.toml
    30-data-ml.toml
    40-agile.toml
    50-product.toml
    60-finance.toml
    70-sber-jazz.toml
    80-roles.toml
    90-anglicisms.toml
    95-abbr-spelled.toml
    99-numbers-units.toml
  eval/
    replace-pairs.jsonl  # текстовые пары без аудио
```

### Формат записи (TOML)

```toml
[pack]
name = "it-infra"
layer = "builtin"          # builtin | project | meeting
category = "it-infra"

[[entries]]
id = "kubernetes"
canon = "Kubernetes"
variants = ["кубернетес", "k8s", "кей восемь эс"]
category = "it-infra"
weight = 1.0
whole_word = true          # границы слова (аббревиатуры)
fuzzy = true               # участвует в opt-in fuzzy
context = ""               # подсказка человеку, не рантайм-фильтр
notes = ""
```

Плоский legacy `[glossary] "from" = "to"` по-прежнему поддерживается (`config/asr_glossary.toml`).

### Слои и конфликты

| Слой | Кто наполняет | Приоритет |
|------|---------------|-----------|
| `builtin` | репозиторий | ниже |
| `project` | команда / `~/.jazz-scribe/glossary/` (план) | выше |
| `meeting` | на встречу / CLI | наивысший |

При одинаковом variant: выше слой, затем выше `weight`, затем более длинный ключ при apply.  
Exact всегда до fuzzy. Fuzzy не трогает токены короче `fuzzy_min_token_len` (default 5).

### Анти-ложные срабатывания

- Не класть в variants короткие русские омонимы (`сок`, `нда`, `под`, …).  
- Короткие лат. аббревиатуры — только `whole_word=true` + spelled variants (`эс ди кей`→`SDK`).  
- Категории вроде `Pod`/`Node`/`Secret` **не** вносятся как голые короткие каноны без уникального контекстного variant.  
- Eval negatives из SOVA-реплик обязательны перед promote в default.  
- Не включать expanded packs в default без регрессии SOVA + golden.

## 3. Механизмы по движку (рекомендация)

| Рычаг | Whisper | GigaAM | Рекомендация |
|-------|---------|--------|--------------|
| Prompt terms (≤40) | да | нет | meeting-слой: SaluteJazz + проектные имена |
| Exact post-replace | да | да | основной путь; packs opt-in |
| Fuzzy post-replace | да | да | только `--asr-glossary-fuzzy`, длинные термины |
| Hotwords | нет в коде | нет | не обещать |

## 4. Стартовый черновик

Подключено в репо (не default):

- **~560 entries / ~1280 variants** по категориям выше (после чистки омонимов).  
- Источники вариантов: известные ошибки polish 0.1.19 (`фаспорта`, `Salute Jazz`, `Jigga A.M.`), типичные RU-произношения IT/финтех/Agile, Сбер/SaluteJazz из продукта и roadmap — **без выдуманных внутренних фактов заказчика**.  
- Имена в `80-roles`: только роли + фикстуры golden (`Иван Петров`, `Анна Сидорова`).  
- Пример омонима, снятого с замера: `куда`≠`CUDA`.

Включение:

```bash
jazz-scribe selftest ... --asr-glossary-file config/glossaries/manifest.toml
jazz-scribe live ... --asr-glossary-file config/glossaries/manifest.toml --asr-glossary-fuzzy
```

## 5. Eval и замеры

1. `config/glossaries/eval/replace-pairs.jsonl` — позитивы (должна сработать замена) и негативы (SOVA/омонимы не трогать).  
2. `scripts/measure_jargon_glossary_replay.py` — replay golden hyps + re-polish SOVA hyp texts.  
3. Артефакты: `docs/verification/jargon-sets-ru-2026-12-05/`.

### Результаты (2026-12-05, text replay)

| Набор | default polish | expanded exact | expanded+fuzzy |
|-------|---------------:|---------------:|---------------:|
| smoke_ru | 0.000 | 0.000 | 0.000 |
| meeting_ru | 0.075 | 0.075 | 0.075 |
| hard_terms_ru (synthetic TTS hyps) | 1.183 | 1.183 | 1.183 |
| SOVA GigaAM hyps | 0.106 | **0.106** | 0.106 |
| SOVA FW medium hyps | 0.378 | 0.378 | 0.378 |
| replace-pairs positive hit | — | **1.00** (37/37) | — |
| replace-pairs negative unchanged | — | **1.00** (11/11) | — |

Вывод: expanded packs **не ухудшают** SOVA/golden на text replay; synthetic hard_terms hyps слишком шумные, чтобы показать выигрыш без реального IT-audio. **В default не включаем.**

**Критерии promote в default:**  
- SOVA WER не хуже baseline (±0.005);  
- golden smoke/meeting не хуже;  
- hard_terms / replace-pairs positives ↑;  
- negative unchanged rate ≈ 1.0.

## 6. План наполнения

| Приоритет | Источник | Кто | Куда |
|-----------|----------|-----|------|
| P0 | Ошибки `replace-pairs` / hard_terms replay | ASR agent | `builtin/30-data-ml`, `70-sber-jazz` |
| P1 | Протоколы/transcript заказчика (без ПДн) | заказчик → agent | слой `project` |
| P1 | Список терминов команды (CSV/TOML) | заказчик | `--asr-glossary-file` / project pack |
| P2 | Повторяющиеся ошибки nightly eval | eval loop | builtin + pairs |
| P2 | На встречу: имена участников, кодовые имена | оператор | meeting pack / `--asr-glossary` |
| P3 | Реальные IT-meeting WAV | заказчик | новый corpus (не espeak) |

Правило: каждый новый variant с риском омонима → negative pair в `eval/replace-pairs.jsonl`.

## 7. Решение заказчику

1. **Сейчас:** оставить product default (малый glossary + numbers). Expanded packs — **opt-in**.  
2. **Включить packs на пилоте** IT/финтех встреч через `--asr-glossary-file config/glossaries/manifest.toml`.  
3. **Fuzzy** не включать глобально, пока negative rate и SOVA не подтверждены на пилоте.  
4. Прислать 20–50 своих терминов/аббревиатур проекта → слой `project`.  
5. Когда появится реальный IT-audio corpus — повторить gate и решить, поднимать ли builtin в default (отдельный релиз, с регрессией).
