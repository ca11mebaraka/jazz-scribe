# Дизайн: Jev (TypeSafe) в тестировании jazz-scribe

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design / ждём ответа по секрету и privacy** — определение Jev подтверждено заказчиком; реализации и merge нет до согласования имени секрета и политики облака.  
Issue: [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`selftest-ru.md`](selftest-ru.md), ADR [`0003-llm-provider-layer.md`](../adr/0003-llm-provider-layer.md), эпик eval [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

## 1. Определение (подтверждено)

Источник заказчика: [Jev (AI model) — Wikipedia](https://en.wikipedia.org/wiki/Jev_(AI_model)) (статья с VM **доступна**). Доки TypeSafe: [Quick start](https://docs.typesafe.ai/introduction/quickstart), [Primitives](https://docs.typesafe.ai/primitives), [System One API](https://docs.typesafe.ai/api/system-one), [Models](https://docs.typesafe.ai/models), [анонс](https://typesafe.ai/blog/introducing-system-one-models-and-jev).

**Jev** — проприетарная дискриминативная модель TypeSafe AI (класс System One). Не генерирует текст: на входе `state` + типизированные `questions`, на выходе распределения вероятностей и производные `choice` / `score` / `noul` / `confidence` (и экспериментальный `box` для изображений в 1.14). Обучение — RLCD на синтетике; выход рассчитан на потребление кодом, не человеком.

| Параметр | Значение |
|----------|----------|
| API | `POST https://api.typesafe.ai/v1/systemone` |
| Auth | `Authorization: Bearer <API_KEY>` |
| Env (в доках) | `TYPESAFE_API_KEY` (также `TYPESAFE_BASE_URL`, `TYPESAFE_DEFAULT_MODEL`) |
| Модель | алиас `jev-latest` → pin версией (напр. `jev-1.14.0`) для стабильных порогов |
| Типы вопросов | `noul` (да/нет → p∈[0,1]), `choice` (одна опция + confidence), `score` (позиция на шкале), `box` (картинки, нам пока не нужен) |
| Параллелизм | все вопросы в одном запросе независимы; зависимость → второй запрос в коде |
| Контекст | по умолчанию ~64k / 32k per-question; long-context — отдельный header |
| Latency (заявлено) | ~70–500 ms end-to-end |

В репозитории jazz-scribe раньше упоминаний Jev не было. Это **не** SaluteJazz SDK (`JAZZ_SDK_KEY`) и не отдельный Jazz Events API.

Ключ API в репозиторий и чат **не** кладём — только Cursor Secrets / Actions Secrets.

## 2. Зачем Jev в тестировании jazz-scribe

Не заменяет WER/CER и live smoke: **дополняет** там, где строковый align или schema-check недостаточны.

Типичный паттерн: `state` = гипотеза ASR / протокол / пара (эталон, гипотеза); `questions` = атомарные суждения («тезис X покрыт?», «есть ли выдуманный action item?», класс ошибки); код сравнивает ответы с ожидаемыми порогами / ветками.

Сильные стороны для нас: калиброванные вероятности и confidence → пороги escalate/fail; speculative fan-out (много вопросов за один вызов); нет парсинга свободного текста LLM-judge.

Ограничения: облако (privacy); не генерирует эталоны; вопросы должны быть атомарными; не для PCM/join/SDK.

## 3. Вопросы заказчику (оставшиеся блокеры)

Определение закрыто ссылкой на Wikipedia. До кода нужны:

1. **Имя секрета** в Cursor / GitHub Actions? Предлагаем `TYPESAFE_API_KEY` (как в доках). Значение ключа **не** присылать в чат.
2. Разрешена ли отправка **синтетических** транскриптов/протоколов на `api.typesafe.ai`? (см. `privacy.md`; живые записи встреч — нет по умолчанию.)
3. Pin модели: `jev-latest` или фиксированный id (`jev-1.14.0` / `jev-1.13.0`)?
4. Бюджет: nightly opt-in достаточно, или ещё local-only? Лимиты RPS/токенов известны?
5. Приоритет первой волны: semantic ASR, judge протоколов, или оба?

## 4. Встраивание в контур тестирования

### 4.1. Роли

| Слой | Роль Jev | Без Jev остаётся |
|------|----------|------------------|
| Offline ASR (`evals loop`) | Semantic pass: «гипотеза сохраняет смысл эталона?» (`noul`/`score`); `choice` класса ошибки на fail-кейсах | WER/CER/RTF, golden, promote/rollback |
| Protocol / LLM (ADR 0003) | Judge покрытия action items / decisions / hallucination (`noul`/`choice`/`score`) vs golden protocol | JSON schema + extractive |
| Live selftest | Post-hoc после dual-join: покрытие эталонных тезисов корпуса | join, latency/loss, live WER |
| Nightly / hillclimb | Вторичный gate «нет semantic-регрессии»; **не** рычаг hillclimb | primary WER на golden |

### 4.2. Фикстуры и ground truth

- Корпуса: selftest + `testdata/protocol/golden/` (синтетика, без ПДн).
- Манифесты `evals/jev/<case_id>.json`: `state_builder` (как собрать state из hyp/ref/protocol) + `questions[]` + `expect` (пороги `noul`, ветка `choice`, диапазон `score`, min `confidence`).
- Ожидания — в git; сырые ответы Jev — в `evals/history/` / Actions artifacts.
- Jev **не** пишет ground truth текст.

Пример (иллюстрация, не код продукта):

```json
{
  "id": "protocol_action_cover_01",
  "state": {
    "reference_actions": ["Согласовать дату демо с Антоном"],
    "protocol": { "actions": ["..."] }
  },
  "questions": {
    "covers_demo": {
      "type": "noul",
      "instructions": "Does `protocol.actions` include the substance of `reference_actions[0]`?"
    },
    "hallucinated_extra": {
      "type": "noul",
      "instructions": "Does `protocol.actions` invent a concrete commitment absent from `reference_actions`?"
    }
  },
  "expect": { "covers_demo.noul_min": 0.8, "hallucinated_extra.noul_max": 0.3 }
}
```

### 4.3. Метрики

- Pass-rate кейсов vs `expect` (с учётом confidence: low-confidence → `uncertain`, не silent fail).
- Согласованность с WER: «Jev fail ∩ WER pass» / наоборот → кандидаты в новые фикстуры.
- Latency, `usage.input_tokens`, стоимость nightly (в report, без ключей).
- Пороги в `config/evals.toml` `[jev]`; skip если секрета нет.

### 4.4. Live selftest

- Комнаты по-прежнему через `JAZZ_SDK_KEY` + `createRoom`.
- После live smoke: при секрете Jev — judge по отчёту + эталонным тезисам; иначе `skipped: no_jev_secret`.

### 4.5. Ночной цикл

| Режим | Jev |
|-------|-----|
| PR smoke | Выкл (детерминизм, без облака) |
| Nightly full | Opt-in после offline ASR (+ optional live): batch `systemone` по кейсам ≤ `target_tier` |
| Local deep | Явный флаг, напр. `evals loop --jev` |

Артефакты: `kind: jev` в history jsonl + сводка в report / dashboard [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

### 4.6. Секреты и зависимости

- Env / Cursor Secrets / Actions Secrets only.
- В config — только **имя** переменной (`api_key_env`), значение не в git.
- Предлагаемое имя: `TYPESAFE_API_KEY`.
- Облако **не** default; WER/CER/selftest без Jev остаются полными.
- В запросы — только синтетика; scrub ключей в логах как у `JAZZ_SDK_KEY`.
- HTTP-клиент тонкий (stdlib/`httpx`) или официальный SDK; pin модели в config.

## 5. План PR после согласования §3

| Шаг | Содержание |
|-----|------------|
| 0 | Имя секрета + privacy OK + pin модели |
| 1 | Этот design → `accepted` |
| 2 | Клиент System One + unit на mock HTTP; config |
| 3 | 3–5 кейсов (ASR semantic и/или protocol judge) + scorer |
| 4 | Hook `evals loop --jev` / nightly opt-in; `testing.md` / user-guide |
| 5 | Пороги + строка в dashboard #108 |

**Сейчас:** только этот дизайн + backlog #114. Реализацию не начинать до §3.

## 6. Ссылки

- Wikipedia: https://en.wikipedia.org/wiki/Jev_(AI_model)  
- Docs: https://docs.typesafe.ai/introduction/quickstart · https://docs.typesafe.ai/primitives · https://docs.typesafe.ai/api/system-one · https://docs.typesafe.ai/models  
- Blog: https://typesafe.ai/blog/introducing-system-one-models-and-jev  
