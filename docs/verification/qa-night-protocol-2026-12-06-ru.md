# Ночной QA: качество протокола встречи + Jev (2026-12-06)

Дата прогона: **2026-12-06** (Europe/Moscow, ночная смена с 2026-12-05).  
Репозиторий: `ca11mebaraka/jazz-scribe`, ветка `main` (база `v0.1.21`).  
Область: генерация/оценка протокола. **Не трогали:** ASR-код/параметры, `bridge/`, Node, глоссарии. Версию и теги не поднимали.

Privacy: только **синтетические** фикстуры; секрет `TYPESAFE_API_KEY` использовался из окружения, значение не печаталось и не коммитилось.

## 1. Golden-набор

Расширен `testdata/protocol/golden/` → **16 сценариев** (+ README/manifest):

| ID | Стиль | Фокус |
|---|---|---|
| `g01_standup` | планёрка | решения + поручения |
| `g02_planning` | планирование | сроки по дням недели |
| `g03_long_ru` | длинный микс | повторы/dedup |
| `g04_no_decisions` | brainstorm | пустые decisions/actions |
| `g05_unclear_owners` | без имён | `owner=null` |
| `g06_anglicisms` | англицизмы | термины без искажения |
| `g07_retro` | ретро | DoR / action items |
| `g08_interview` | интервью | next steps, без выдуманного оффера |
| `g09_incident` | инцидент | rollback / постмортем |
| `g10_debate` | спор | итоговое, не отвергнутое решение |
| `g11_interruptions` | перебивания | финальные формулировки |
| `g12_slips` | оговорки | финальные числа/сроки |
| `g13_numbers_deadlines` | числа | точные даты и величины |
| `g14_implicit_actions` | неявные поручения | «пусть/надо/пожалуйста» |
| `g15_asr_noise` | шум ASR | GigaAM/Whisper-подобные артефакты |
| `g16_two_hour` | ~2ч | хвост, чанкинг, память/время |

На каждый кейс: `transcript.txt`, `participants.json`, `expected.protocol.json`, `notes.md`.  
Сидер: `scripts/seed_protocol_golden.py`.

## 2. Локальный judge + метрики (extractive)

Модуль: `src/jazz_scribe/llm/golden_score.py` (`python -m jazz_scribe.llm.golden_score`).

### Baseline (до рычагов extractive)

| Метрика | Значение |
|---|---:|
| decision_recall | 1.00 |
| action_f1 | **0.60** |
| owner_accuracy | 1.00 (на найденных) |
| deadline_accuracy | 1.00 (на найденных) |
| format_ok_rate | 1.00 (после уточнения scorer) |
| hallucination_cases | 0 |

Слабые места baseline: пропуск 1-го лица (`подготовлю`/`сделаю`), дедлайны «до среды/пятницы», неявные «пусть X / надо», дубликаты в хвосте, ложный разбор «кто возьмёт».

### После рычагов (по одному)

| # | Рычаг | Эффект |
|---|---|---|
| 1 | глаголы обязательств 1/3 лица | покрытие standup/planning/retro |
| 2 | дедлайны (даты, дни недели, «завтра», время) | weekday/date recall |
| 3 | неявные поручения (`нужно`/`пусть`/обращение) | g14/g05 |
| 4 | near-dup collapse | g03 без двойной документации |
| 5 | topic markers + фильтр «кто возьмёт» / acknowledgements | меньше шума |

**Итог extractive suite (16/16):**

| Метрика | После |
|---|---:|
| decision_recall | **1.00** |
| action_f1 | **1.00** |
| owner_accuracy | **1.00** |
| deadline_accuracy | **1.00** |
| format_ok_rate | **1.00** |
| hallucination_cases | **0** |

Регрессия: `tests/test_protocol_golden_suite.py` (пороги + рычаги + 2ч + hierarchical chunking).  
Полный `pytest`: **332 passed**.

## 3. Промпты (LLM path)

Один содержательный рычаг в `system.txt` / `chunk_user.txt` (и package, и `prompts/ru/`):

- самопоправки → финальные числа/сроки;
- перебивания → завершённые формулировки;
- шум ASR → не превращать филлеры в факты;
- неявные поручения → `owner=null`, если исполнитель не назван;
- после спора → итоговая позиция.

Локальный LLM (Ollama) на VM **недоступен** — облачный protocol-run опционален и не выполнялся (нет localhost LLM; внешний chat LLM не требовался заданием как обязательный). Extractive = гарантированный offline-путь + fallback.

## 4. Jev judge (`~typesafe/jev-latest`)

- Endpoint: `POST https://api.selectel.ru/aig/v1/decisions`
- Модель ответа: `typesafe/jev-1.14`
- Ключ: `TYPESAFE_API_KEY` present (len=57)
- Новые кейсы: owner/deadline, slips, empty brainstorm, ASR noise (плюс прежние cover/missing/hallucination)

**Результат: pass по всем 7 кейсам** (синтетика only).

| case_id | status | заметные noul |
|---|---|---|
| protocol_action_cover_01 | pass | covers=0.99, halluc=0.02 |
| protocol_asr_noise_cover_01 | pass | smoke=0.93, changelog=0.97, filler=0.10 |
| protocol_empty_no_hallucination_01 | pass | invent act/dec ≈0.05/0.04 |
| protocol_hallucination_01 | pass | covers=0.99, halluc=0.96 (ожидаемо высок) |
| protocol_missing_action_01 | pass | covers_all=0.03 (ожидаемо низкий) |
| protocol_owner_deadline_01 | pass | owners/deadlines=0.99 |
| protocol_slips_final_number_01 | pass | final amount/date=0.98, retracted=0.04 |

Latency: большинство ~1–3 s; отдельные кейсы до ~60–125 s (ретраи/SSL Selectel) — судья всё равно зелёный.

## 5. ASR-шум и длинная встреча

### `g15_asr_noise`

Extractive: decision_recall=1.0, action_f1=1.0 на smoke/deadline; changelog из фонетического «падгатовлю/ченджлог» остаётся слабым местом extractive (Jev-кейс с уже восстановленным protocol — pass). Промпт-правило #10 фиксирует ожидаемое поведение LLM-пути.

### `g16_two_hour` (~2 часа синтетики, 68 строк)

| Показатель | Значение |
|---|---:|
| extractive wall time | ~5 ms |
| peak traced memory | ~28 KiB |
| action_f1 / decision_recall | 1.0 / 1.0 |
| chunking `context_limit_chars=1200` | 6 чанков |
| покрытие хвоста | ADR / матрица рисков / вопрос про квоту попадают в разные чанки (не только head) |

Hierarchical builder с fake provider: ≥2 complete-вызова (chunk+merge), late action сохраняется.

## 6. Round 2 — hard / held-out / Jev stability

Контекст: метрики 1.0 на easy `g*` означали слишком лёгкий набор. Round 2 добавляет сложность и **held-out**, на котором правила не тюнятся.

### 6.1 Набор

| Split | Кейсы | Назначение |
|---|---|---|
| `dev` easy (`g01`–`g16`) | 16 | smoke / регрессия |
| `dev` hard (`h01`–`h08`) | 8 | тюнинг рычагов |
| `heldout` (`ho01`–`ho06`) | 6 | только отчёт метрик |

Сложность: ASR glue/split + фонетика, «надо бы кому-то», отмены/пересмотры, спор без итога, multi-owner, относительные сроки, 1–2ч сессии, негативные «как будто/в теории».

Сидер: `scripts/seed_protocol_golden_round2.py`. Манифест `testdata/protocol/golden/manifest.json` v2.

### 6.2 Метрики extractive (после рычагов)

Артефакт: [`protocol-golden-splits-2026-12-06.json`](protocol-golden-splits-2026-12-06.json).

| Split | decision_recall | action_f1 | deadline_acc | hall_cases |
|---|---:|---:|---:|---:|
| **dev_easy** (до=после) | 1.00 | 1.00 | 1.00 | 0 |
| **dev_hard baseline** | 0.75 | 0.83 | 0.80 | 2 |
| **dev_hard after** | **1.00** | **0.96** | **1.00** | **0** |
| **heldout baseline** | 0.50 | 0.56 | 1.00* | 2 |
| **heldout after** (не тюнили) | **1.00** | **0.94** | **1.00** | **0** |

\* до фикса long-plant minutes / scoring.

Held-out **не 1.00** по action_f1 (0.94) — сигнал, что набор больше не «вызубрен» под правила. Easy остаётся зелёным smoke.

### 6.3 Рычаги (только hard-dev)

| # | Рычаг | Эффект на hard-dev |
|---|---|---|
| A | Hedge-фильтр (`как будто` / `в теории` / `можно было бы`) | негативы без structured items |
| B | Retraction (`отменяем`/`пересматриваем`) → drop last decision | финальная среда, не понедельник |
| C | Relative deadlines (`через N недель`, `к концу месяца`) | deadline_acc → 1.0 |
| D | Multi-owner (`я и X`, `совместно с/со X`) | парные owners |
| E | ASR soft (phonetic + boundary insert) + dedupe | glue/split recall |
| F | Убрать ложный `берём` как action | empty debate без поручений |

Промпт: правила 11–14 (retract / hedge / multi-owner / relative deadlines).

### 6.4 Jev stability (3 повтора)

Подмножество из 5 fixtures (cover, hallucination, retract, neg-empty, owner/deadline), 3 прогона.

Артефакт: [`jev-stability-round2-2026-12-06.json`](jev-stability-round2-2026-12-06.json).

| Показатель | Значение |
|---|---|
| all_pass | **true** (5/5 × 3) |
| max noul range | **0.01** |
| mean pstdev | **0.002** |
| latency | сильно плавает (≈6–250 s) из‑за SSL/ретраев Selectel; **оценки стабильны** |

### 6.5 Негативы / галлюцинации

- `h08_neg_tempting_language`, `ho05_neg_no_commitments`: decisions/actions пустые при условной лексике.
- Forbidden-check считается только по structured fields (не по summary), иначе extractive summary даёт ложные hits.

## 7. Round 3 — held-out жанры, taxonomy, ASR WER, format, latency

Контекст: после round 2; CI gate — **по SHA своих коммитов** (с `158bee2` concurrent push больше не отменяет чужие прогоны).

### 7.1 Held-out +12 жанров (без тюнинга)

Сидер: `scripts/seed_protocol_golden_round3.py`. Manifest **v3**, held-out **18** (+ hard-dev `h09`/`h10`).

Жанры: планёрка, ретро, интервью, брейншторм (neg), SEV-1, ru/en mix, спор+«передумали», 2ч multi-theme, diarization noise, числа словами, implicit pair, unresolved debate.

| Split | decision_recall | action_f1 | deadline_acc | hall |
|---|---:|---:|---:|---:|
| **dev_easy** | 1.00 | 1.00 | 1.00 | 0 |
| **dev_hard** (после рычагов) | **1.00** | **1.00** | **1.00** | 0 |
| **heldout** (не тюнили) | **1.00** | **0.94** | **1.00** | 0 |

Held-out residual: `ho01` ASR precision, `ho09` «согласую» (не добавляли глагол под held-out), `ho17` soft «надо» precision.

### 7.2 Error taxonomy + рычаги (только hard-dev)

Артефакт: [`protocol-error-taxonomy-2026-12-06.json`](protocol-error-taxonomy-2026-12-06.json). Модуль: `jazz_scribe.llm.error_taxonomy`.

| Тип | Рычаг (hard-dev) | Before → After (на целевых) |
|---|---|---|
| asr_content_loss / false_action precision | phonetic non-greedy + verb\|object unglue (`падгатовлюченджлог`→`подготовлю changelog`) | h01 F1 0.67→**1.00**; hard-dev F1 0.96→**1.00** |
| missed_decision (числа словами) | number-word → digits (`три тысячи`→`3000`, `к двадцатому`→`к 20`) | h09 decision/deadline → **1.00** |
| glued_themes | theme markers → отдельные discussion titles + meta.themes | h10 themes A/B/C |
| wrong_owner_or_deadline | `пусть X и я` multi-owner; `к N числу` deadline | owners/deadlines hard-dev **1.00** |
| hallucination | (без новых рычагов; hedge/retract уже в r2) | 0 cases |

### 7.3 ASR WER degradation curve

Инжектор: `jazz_scribe.llm.asr_noise` (sub/del/glue/speaker-swap). Набор: 16 easy-dev. Артефакт: [`protocol-asr-wer-curve-2026-12-06.json`](protocol-asr-wer-curve-2026-12-06.json).

| WER target | realized≈ | action_f1 | decision_recall |
|---|---:|---:|---:|
| 0% | 0.00 | **1.00** | **1.00** |
| 5% | 0.04 | 0.93 | 0.94 |
| 10% | 0.11 | 0.86 | 0.94 |
| 20% | 0.19 | 0.90 | 0.72 |
| 30% | 0.26 | 0.83 | 0.66 |

### 7.4 Детерминизм / стоимость / контекст

- Rule-based (`provider=none`): 3× одинаковый `to_dict` (тест).
- Default: `provider=none`, `allow_cloud=false`; remote openai_compatible без `allow_cloud` → ValueError.
- LLM path: `context_limit_chars=12000` + chunk overlap (без облачного прогона — local Ollama на VM нет).

### 7.5 Форматирование md/json

- `source_ts` на decisions/actions; `protocol.md` со ссылками `[timestamp]`.
- Сортировка action_items по owner/deadline/what.
- `jazz_scribe.llm.format_check`: schema, RU/mojibake, sort, timestamps.

### 7.6 Jev latency как метрика (не флак)

- `JevLatencyStats` (p50/p95/max/mean) + `latency_tolerance_p95_ms=180000` в `config/evals.toml`.
- Score pass/fail **не** зависит от latency; `within_tolerance` — отдельный сигнал.
- Прогон subset 5/5 pass: p50≈1.4 s, p95≈64 s, max≈64 s, **within_tolerance=true**.  
  Артефакт: [`jev-latency-round3-2026-12-06.json`](jev-latency-round3-2026-12-06.json).

## 8. Round 4 — anti-overfit, deadlines, i18n, long, exports

Контекст: hard-dev F1=1.00 после r3 выглядел «слишком хорошо». Round 4 проверяет переобучение и расширяет сроки/формат.

### 8.1 Paraphrase probe (не тюним)

Сидер: `scripts/seed_protocol_golden_round4.py`. Split **`probe`** (10 перефразированных сценариев, другие имена/EN формулировки).

| Split | decision_recall | action_f1 | deadline_acc | hall |
|---|---:|---:|---:|---:|
| dev_easy | 1.00 | 1.00 | 1.00 | 0 |
| dev_hard | 1.00 | 1.00 | 1.00 | 0 |
| heldout | 1.00 | 0.94 | 1.00 | 0 |
| **probe** | **1.00** | **0.98** | **0.71** | 0 |

Probe action_f1 **< 1.0** и deadline_acc **0.71** — рычаги не полностью «зазубрены» под RU hard-dev лексику; gap в основном на EN relative deadlines / optional phrasing. Артефакт: [`protocol-probe-paraphrase-2026-12-06.json`](protocol-probe-paraphrase-2026-12-06.json).

### 8.2 Adversarial FP

`adv01` negation, `adv02` joke/hypothetical, `adv03` past+quotes → **0** false structured / hallucination на allow_empty кейсах; live decision в adv03 сохраняется.

### 8.3 Относительные сроки (Europe/Moscow)

Модуль `jazz_scribe.llm.deadlines`: якорь из timestamp транскрипта, TZ Europe/Moscow.

| Фраза | Якорь | ISO |
|---|---|---|
| к пятнице | 2026-12-06 (вс) | 2026-12-11 |
| к пятнице | 2026-12-11 (пт) | **2026-12-18** (граница: +7) |
| через две недели | 2026-12-06 | 2026-12-20 |
| до конца квартала | 2026-12-06 | 2026-12-31 |

`h11`/`h12` hard-dev зелёные; deadline в action = `фраза → YYYY-MM-DD`.

### 8.4 Многоязычность

`h13` latin names + ru/en; EN commitment verbs (`I'll prepare` / `We decided`) + hedge/cancel EN. Probe EN scenarios подтверждают перенос без подгонки под probe.

### 8.5 Длинные 3ч

`h14_three_hour_mid_decisions`: mid decisions (мин 35/120) живы; themes A/B/C в meta. Extractive ≈7 ms; LLM chunking `context_limit=1200` → 3 чанка. Артефакт: [`protocol-long-meeting-timing-2026-12-06.json`](protocol-long-meeting-timing-2026-12-06.json). Default provider=`none`, cloud opt-in.

### 8.6 Формат md/json/html

`render_protocol_md` / `render_protocol_json` / `render_protocol_html`; единая схема секций; snapshot `tests/snapshots/protocol/h11_deadline_moscow_anchor.md`; format_check schema/timestamps/sort.

### 8.7 CI note

`cbbaa4d` CI упал на **чужом** ASR import (`_CHUNK_SAMPLES` после longform refactor). Фикс пришёл отдельно в последующих main-коммитах (не protocol). Round-4 пушит поверх уже починенного tip; gate — **по SHA round-4**.

## 9. Round 5 — сроки/исполнители обобщённо, dedupe, CI floors

Контекст: probe deadline_acc **0.71** после r4. Round 5 чинит обобщающими правилами (не подстрочными фикстурами) и поднимает пороги.

### 9.1 Сроки (до → после)

Пробелы probe: `by 09:00`, `by the twelfth`, `by end of month`, next-week weekday, after-event, ranges.

Обобщения в `deadlines.py`: ordinals, clock times, end-of-period EN/RU, next-week weekday (оба порядка слов), `после X` → `after:…`, date ranges → end date. Windows: ZoneInfo fallback UTC+3 без `tzdata`.

| Split | deadline_acc r4 | deadline_acc r5 |
|---|---:|---:|
| probe | 0.71 | **1.00** |
| heldout | 1.00 | **1.00** |
| dev_hard | 1.00 | **1.00** |

### 9.2 Исполнители

- 3-е лицо `Иван возьмёт…`
- 1-е лицо → speaker
- `Маша с Петей` (только известные participants)
- `кто-нибудь` → `owner=null`
- hard-dev `h16` зелёный

### 9.3 Dedupe / cancel / status

- `снимаем/не делаем` → drop matching actions (soft stem)
- past-meeting + `сделано` → `status=done`
- `h17` без ложной миграции

### 9.4 Сводная таблица + CI floors

Модуль `jazz_scribe.llm.suite_metrics` + тест `test_suite_metrics_floors_ci_gate`.

| Split | decision_recall | action_f1 | deadline_acc | hall / FP |
|---|---:|---:|---:|---:|
| dev_easy | 1.00 | 1.00 | 1.00 | 0 |
| dev_hard | 1.00 | 1.00 | 1.00 | 0 |
| heldout | 1.00 | 0.94 | 1.00 | 0 |
| probe | 1.00 | 0.98 | **1.00** | 0 |
| adversarial | — | — | — | FP rate **0.0** |

Пороги (допуск): probe/heldout deadline≥0.90 / action_f1≥0.90; hard-dev≥0.90; adversarial FP=0.  
Артефакт: [`protocol-suite-metrics-2026-12-06.json`](protocol-suite-metrics-2026-12-06.json).

### 9.5 CI note

`c104f9a` упал на Windows: import-time `ZoneInfo("Europe/Moscow")` без tzdata — следствие r4 deadlines. Round-5 добавляет fallback UTC+3.

## 10. Round 6 — свежий probe, роли наборов, human-read, perf

Контекст: после r5 «probe=1.00» больше не слепой сигнал. Round 6 разделяет роли и честно меряет новый probe.

### 10.1 Sealed probe v2 (one-shot, без тюнинга)

1. Sealed bank ≥36 фраз: [`protocol-probe-v2-phrases-sealed-2026-12-06.md`](protocol-probe-v2-phrases-sealed-2026-12-06.md)
2. 12 кейсов `np01`…`np12`
3. **Один** прогон без правок правил:

| Split | decision_recall | action_f1 | deadline_acc | owner_acc |
|---|---:|---:|---:|---:|
| **probe (np*)** | 1.00 | **0.54** | **0.14** | 1.00* |

\*owner_acc только по matched actions. Артефакт: [`protocol-probe-v2-oneshot-2026-12-06.json`](protocol-probe-v2-oneshot-2026-12-06.json).

Разбор gaps (не чинили в r6): EN commitment (`I'll own`, `ask X to`, `will take`); RU `подхватит`/`поручаем`/`на мне с`; сроки `середина недели`/`EOD`/`COB`/`early next week`/`полторы недели`/`начало января`/`двадцатые`/`before|after event` EN.

### 10.2 Роли наборов

| Role | IDs | Назначение |
|---|---|---|
| dev | g*/h*/adv* | тюнинг |
| validation | pp* | пороги / CI floors |
| test | ho* | **frozen** до релиза |
| probe | np* | blind one-shot |

Протокол: [`protocol-split-roles-2026-12-06.md`](protocol-split-roles-2026-12-06.md). CI floors только `dev_*` + `validation` (+ adversarial FP=0).

### 10.3 Human-read (5 встреч)

Кейсы: `g01`, `h11`, `h14`, `h16`, `ho04` → [`protocol-human-review-round6/`](protocol-human-review-round6/).

Системные фиксы (не под probe):
- фильтр filler «обсуждение без фиксации» в 3ч
- summary из решений/actions, не echo транскрипта
- polish `what` (убрать «Я сделаю» / хвост срока)
- md: ISO-срок, без `статус: open`, компактный `[HH:MM]`

h14: ~2.1k → ~0.65k символов md без воды.

### 10.4 Perf 3ч

Extractive `h14`: ~единицы ms, peak ≪32 MiB (см. [`protocol-perf-3h-round6-2026-12-06.json`](protocol-perf-3h-round6-2026-12-06.json)). Локальный LLM endpoint недоступен → LLM mode skipped.

### 10.5 Сводная таблица (после r6 remap + human polish)

| Split | decision_recall | action_f1 | deadline_acc |
|---|---:|---:|---:|
| dev_hard | 1.00 | 1.00 | 1.00 |
| validation (pp*) | 1.00 | 0.98 | 1.00 |
| test (ho*, frozen) | 1.00 | 0.92 | 1.00 |
| probe (np*, blind) | 1.00 | **0.54** | **0.14** |

## 11. Round 7 — обобщение устной речи, probe-v3, mock LLM

Главная находка ночи (r6): probe-v2 F1 **0.54** / deadline **0.14**. Round 7 работает над обобщением, не над «добить цифру».

### 11.1 Ошибки probe-v2 → burn

Таксономия: [`protocol-probe-v2-error-taxonomy-2026-12-06.json`](protocol-probe-v2-error-taxonomy-2026-12-06.json).  
`np*` переведены в **dev** (burned). Честная оценка — только **probe-v3**.

### 11.2 Обобщение (не под фразы v3)

- `oral_normalize`: fillers, самоисправления, trailing hedges
- optional `pymorphy3` via `protocol-morph` extra; stem fallback
- confidence scoring, порог **0.42** (precision-first = published); recall-oriented 0.28 только для экспериментов
- расширены commitment/owner/deadline паттерны (EN ask/have, подхватит/поручаем, EOD/COB, midweek, event before/after, …)

### 11.3 Probe-v3 one-shot (honest)

Sealed: [`protocol-probe-v3-phrases-sealed-2026-12-06.md`](protocol-probe-v3-phrases-sealed-2026-12-06.md) → `n301`…`n312`.

| | action_f1 | deadline_acc | owner_acc |
|---|---:|---:|---:|
| probe-v2 (burned) | 0.54 | 0.14 | 1.00* |
| **probe-v3 honest** | **0.64** | **0.57** | **0.86** |

Улучшение есть, «решено» не выглядит. Артефакт: [`protocol-probe-v3-oneshot-2026-12-06.json`](protocol-probe-v3-oneshot-2026-12-06.json).

### 11.4 LLM provider (контракт)

- Default local: Ollama/`openai_compatible` `127.0.0.1:11434/v1` (llama.cpp совместим)
- Cloud: только `allow_cloud` + secret env
- `MockLLMProvider` + fallback на extractive; контрактные тесты без сети

### 11.5 Published vs honest

| | Split | action_f1 | deadline_acc | CI floor? |
|---|---|---:|---:|---|
| **published** | validation | 0.98 | 1.00 | да (≥0.90) |
| **published** | dev_hard | 0.92 | 0.89 | да (≥0.90 / ≥0.85) |
| **published** | test frozen | 0.92 | 1.00 | нет (baseline) |
| **honest** | probe-v3 | **0.64** | **0.57** | **нет** |

Floors **не ослабляли**.

## 12. Round 8 — LLM providers, hybrid, probe-v4

После r7: probe-v3 **0.64/0.57** — прогресс слабый для «решено». Round 8: burn v3, sealed v4, реальный LLM-путь + hybrid.

### 12.1 Ошибки probe-v3 → burn

Таксономия: [`protocol-probe-v3-error-taxonomy-2026-12-06.json`](protocol-probe-v3-error-taxonomy-2026-12-06.json).  
`n3*` → **hard-dev** (`burned_probe=v3`). Честный замер — только **probe-v4**.

### 12.2 LLM providers (local-first)

| Provider | Endpoint | Default |
|---|---|---|
| `ollama` | `POST {base}/api/chat` | `http://127.0.0.1:11434` |
| `openai_compatible` | `POST {base}/v1/chat/completions` | `…/v1` (Ollama/llama.cpp) |
| `hybrid` | rules → LLM verify | local base_url |
| `none` | extractive only | **продуктовый дефолт** |

- Таймауты + ретраи (408/429/5xx); JSON schema validation; fallback → extractive.
- Логи: provider/model/status/bytes/elapsed — **без текста встречи**.
- Чанки: theme markers (`Тема`/`Topic`/`Блок`) + char budget.
- Cloud: только `allow_cloud=true` + non-loopback `base_url` + env `JAZZ_LLM_API_KEY`.
- Контракт: mock HTTP server в `tests/test_protocol_round8.py` (реальный endpoint не нужен).

### 12.3 Hybrid

Rules = пре-фильтр кандидатов; LLM = верификатор/нормализатор (`prompts/ru/verify_*.txt`).  
`provider=none` → поведение как раньше (паритет-тест).

### 12.4 Probe-v4 one-shot (honest)

Sealed *до* кода: [`protocol-probe-v4-phrases-sealed-2026-12-06.md`](protocol-probe-v4-phrases-sealed-2026-12-06.md) → `n401`…`n412`.

| | action_f1 | deadline_acc | owner_acc |
|---|---:|---:|---:|
| probe-v3 (burned) | 0.64 | 0.57 | 0.86 |
| **probe-v4 honest (extractive)** | **0.56** | **0.17** | **0.83** |

Артефакт: [`protocol-probe-v4-oneshot-2026-12-06.json`](protocol-probe-v4-oneshot-2026-12-06.json).  
На rule-based честный probe снова жёсткий — это ожидаемо; ставка на LLM/hybrid утром.

### 12.5 Published vs honest + дефолт

| | Split | action_f1 | deadline_acc | CI floor? |
|---|---|---:|---:|---|
| **published** | validation | ≥0.90 | ≥0.90 | да |
| **published** | `dev_hard_ci` (без burned) | ≥0.90 | ≥0.85 | да (те же числа) |
| **published** | test frozen | baseline | baseline | нет |
| **honest** | probe-v4 | **0.56** | **0.17** | **нет** |
| **honest** | `dev_hard_burned` | отчёт only | | нет |

**Рекомендация дефолта:** `provider=none` (extractive) в продукте/CI.  
LLM/hybrid — opt-in local (`ollama`/`hybrid`), облако только с явным ключом.

### 12.6 Утренняя проверка на реальном Ollama

```bash
# 1) поднять модель
ollama pull qwen2.5:1.5b-instruct-q4_K_M
# 2) extractive baseline (published/honest)
python scripts/eval_protocol_llm.py --provider none --split all
# 3) Ollama native
python scripts/eval_protocol_llm.py --provider ollama \
  --model qwen2.5:1.5b-instruct-q4_K_M --split probe
# 4) OpenAI-совместимый путь Ollama
python scripts/eval_protocol_llm.py --provider openai_compatible \
  --base-url http://127.0.0.1:11434/v1 --model qwen2.5:1.5b-instruct-q4_K_M --split probe
# 5) hybrid
python scripts/eval_protocol_llm.py --provider hybrid \
  --model qwen2.5:1.5b-instruct-q4_K_M --split probe
```

Скрипт печатает те же `published` / `honest` / `floors`. Подробнее: [`docs/runbook/llm-local.md`](../runbook/llm-local.md).

## 13. Round 9 — локальная Qwen2.5-1.5B + честный hybrid/LLM

После зелёного CI на `4348949` (и hotfix tip): сеть **allow-all** (`cursor-cloud` network-info). На ВМ: `llama-cpp-python` server + **Qwen2.5-1.5B-Instruct Q4_K_M** (Apache-2.0; веса только `/tmp/jazz-llm-models/`, **не в git**). RSS сервера ~3.7 GiB; ~20–30 s/вызов на CPU.

### 13.1 Honest metrics (probe-v4 / validation / dev)

| Mode | Split | action_f1 | deadline_acc | decision_recall | wall | child RSS |
|---|---|---:|---:|---:|---:|---:|
| rules (`none`) | probe-v4 | **0.56** | **0.17** | **0.92** | 0.1 s | ~24 MiB |
| full LLM | probe-v4 | **0.81** | 0.22 | **0.42** | 263 s | ~26 MiB |
| hybrid | probe-v4 | 0.56 | 0.17 | 0.92 | 295 s | ~26 MiB |
| rules | validation | 0.98 | 1.00 | 1.00 | 0.1 s | ~24 MiB |
| full LLM | validation | 0.75 | 0.79 | 0.70 | 266 s | ~26 MiB |
| hybrid | validation | 0.98 | 1.00 | 1.00 | 301 s | ~26 MiB |
| rules | `dev` (60) | 0.91 | 0.86 | 1.00 | 0.3 s | ~24 MiB |
| full LLM | `dev_hard_ci` (20) | 0.61 | 0.43 | 0.40 | 2304 s\* | ~26 MiB |
| hybrid | `dev_hard_ci` (20) | 1.00 | 0.97 | 0.95 | 4201 s\* | ~26 MiB |

\*wall на полном `--split=dev` (60 кейсов); для LLM/hybrid в таблице — facet `published.dev_hard_ci` (overall при `--split=dev` размывается пустыми слотами). Server RSS ~3.7–5.0 GiB.

Артефакт: [`protocol-llm-hybrid-round9-2026-12-06.json`](protocol-llm-hybrid-round9-2026-12-06.json).

### 13.2 Вывод по дефолту

- **Потолок rules на probe подтверждён** (0.56/0.17); 1.5B hybrid **не улучшил** probe (verify слишком слабый / модель мала).
- Full LLM даёт action_f1, но **убивает decision_recall** и ломает validation — **не дефолт**.
- **Дефолт продукта:** `provider=none` без endpoint; при живом loopback — рекомендовать `hybrid` (ADR [`0012`](../adr/0012-protocol-default-rules-vs-hybrid.md)); облако — только opt-in.
- Следующий честный замер: **Qwen2.5-3B Q4** или лучшие verify-промпты (утро / оператор).

### 13.3 Утренняя инструкция

См. [`docs/runbook/llm-local.md`](../runbook/llm-local.md) §7–8. Кратко: `ollama pull qwen2.5:3b-instruct-q4_K_M` (или 1.5B) → `eval_protocol_llm.py` none / hybrid / openai_compatible на `probe`+`validation`. Ожидание CPU 1.5B: probe ~5 мин/режим; 3B ≈ 2×.

## 14. Probe-v5 — ITN contamination check (`db6cbb6`)

После merge ITN/oral deadlines: v4 deadline **0.17→0.83**, но правки смотрели на
`n401`/`n402`/`n403`/`n412` → v4 **не sealed**. Независимый **probe-v5** (`n501`…`n514`),
якорь 2026-12-14; `n4*` burned. Правила под v5 не трогали.

| Bank | Code | action_f1 | deadline_acc |
|---|---|---:|---:|
| v4 | before `82e5bb3` | 0.56 | 0.17 |
| v4 | after `db6cbb6` | 0.56 | **0.83** (contaminated) |
| **v5 sealed** | before | **0.36** | **0.125** |
| **v5 sealed** | after | **0.36** | **0.625** |

**Обобщение:** ITN частично переносится (v5 →0.625), не до «0.83». action_f1 не вырос.
Классы промахов A–D → sealed phrases **probe-v6** (seed позже, только с общими правками).

См. [`protocol-probe-v5-oneshot-2026-12-06.md`](protocol-probe-v5-oneshot-2026-12-06.md), ADR [`0013`](../adr/0013-probe-v5-sealed-after-itn-contamination.md).

## 15. Выводы

1. Oral generalize (r7) помог слабо; **probe-v4 0.56/0.17** был потолком до ITN — затем v4 contaminated.
2. Честный holdout теперь **probe-v5: 0.36 / 0.625** после `db6cbb6`.
3. Published зелёные; burned probes вне CI gate; floors **не ослабляли**.
4. Round 8–9: LLM/hybrid ready; дефолт — **rules без endpoint** (ADR 0012).
5. CI — **по SHA** tip после probe-v5.

## 16. Артефакты

- manifest v9; `n501`–`n514` probe; burned `n4*`+`n3*`+`np*`→dev
- `scripts/seed_protocol_golden_probe_v5.py`, `scripts/eval_probe_before_after.py`
- `docs/verification/protocol-probe-v5-*`, `protocol-probe-v6-phrases-sealed-*`
- `docs/verification/protocol-llm-hybrid-round9-2026-12-06.json`
- `docs/adr/0012-*.md`, `docs/adr/0013-*.md`
- `tests/test_protocol_round8.py` (manifest v9 / probe-v5)
