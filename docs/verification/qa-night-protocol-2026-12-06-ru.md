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

## 7. Выводы

1. Easy golden 1.0 — необходимый smoke, **не** достаточный критерий качества.
2. Hard-dev + held-out показывают реальный прогресс: hard-dev F1 0.83→0.96, held-out F1 0.56→0.94 без подгонки под held-out.
3. Jev noul стабилен (разброс ≤0.01); нестабильна только latency канала.
4. Остаточный gap: ASR phonetics/glue на action precision (h01/ho01), парный owner в некоторых формулировках.

## 8. Артефакты

- `testdata/protocol/golden/**` (+ `h*` / `ho*`, manifest v2)
- `src/jazz_scribe/llm/extractive.py`, `golden_score.py` (`by_split`)
- `scripts/seed_protocol_golden.py`, `scripts/seed_protocol_golden_round2.py`
- `evals/jev/protocol_*.json` (+ retract / neg-empty)
- `tests/test_protocol_golden_suite.py`, `tests/test_protocol_golden_splits.py`
- `docs/verification/protocol-golden-splits-2026-12-06.json`
- `docs/verification/jev-stability-round2-2026-12-06.json`
