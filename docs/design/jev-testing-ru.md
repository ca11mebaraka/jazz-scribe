# Дизайн: Jev (TypeSafe) в тестировании jazz-scribe

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design ready** — решения заказчика зафиксированы; реализация — отдельными PR после merge этого дизайна.  
Issue: [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`selftest-ru.md`](selftest-ru.md), ADR [`0003-llm-provider-layer.md`](../adr/0003-llm-provider-layer.md), эпик eval [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

## 1. Определение (подтверждено)

Источник заказчика: [Jev (AI model) — Wikipedia](https://en.wikipedia.org/wiki/Jev_(AI_model)) (статья с VM **доступна**). Доки TypeSafe: [Quick start](https://docs.typesafe.ai/introduction/quickstart), [Primitives](https://docs.typesafe.ai/primitives), [System One API](https://docs.typesafe.ai/api/system-one), [Models](https://docs.typesafe.ai/models), [анонс](https://typesafe.ai/blog/introducing-system-one-models-and-jev).

**Jev** — проприетарная дискриминативная модель TypeSafe AI (класс System One). Не генерирует текст: на входе `state` + типизированные `questions`, на выходе распределения вероятностей и производные `choice` / `score` / `noul` / `confidence` (и экспериментальный `box` для изображений в 1.14). Обучение — RLCD на синтетике; выход рассчитан на потребление кодом, не человеком.

| Параметр | Значение |
|----------|----------|
| API | `POST https://api.typesafe.ai/v1/systemone` |
| Auth | `Authorization: Bearer <API_KEY>` |
| Секрет | **`TYPESAFE_API_KEY`** (Cursor Secrets / Actions Secrets; значение не в git/чат) |
| Модель | **настраивается в config** (default `jev-latest`; можно сменить на versioned id без кода) |
| Типы вопросов | `noul`, `choice`, `score`; `box` — вне scope первой волны |
| Параллелизм | все вопросы в одном запросе независимы; зависимость → второй запрос в коде |
| Контекст | ~64k / 32k per-question по умолчанию |
| Latency (заявлено) | ~70–500 ms end-to-end |

Это **не** SaluteJazz SDK (`JAZZ_SDK_KEY`) и не Jazz Events API.

## 2. Решения заказчика (2026-12-05)

| Тема | Решение |
|------|---------|
| Имя секрета | `TYPESAFE_API_KEY` |
| Privacy | **Синтетические** фикстуры на `api.typesafe.ai` — можно; **реальные записи/транскрипты встреч** — нельзя |
| Pin модели | Не фиксируем жёстко; версия/алиас — поле в config (default `jev-latest`) |
| Первая волна | Заказчик не указал → выбрано командой, см. §3 |

Пробный вызов API с этой VM (2026-12-05): секрет `TYPESAFE_API_KEY` в окружении **отсутствовал** — smoke не выполнялся. После добавления секрета в Cursor — один smoke `GET /v1/models` или минимальный `systemone` (без печати ключа).

## 3. Первая волна (выбор и обоснование)

**Выбор: protocol judge на синтетических golden-протоколах (offline, nightly opt-in).**

| Кандидат | Польза | Стоимость / риск | Вердикт |
|----------|--------|------------------|---------|
| **A. Protocol judge** (golden) | Закрывает дыру ADR 0003 (action/decision/hallucination), где schema+WER бессильны; корпуса уже есть | Короткие JSON state + 2–4 `noul` на кейс; без live/SDK/аудио | **Волна 1** |
| B. Semantic ASR | Ловит «WER ок, смысл нет» | Длиннее state (ref+hyp); частично дублирует WER/CER; польза выше на T2+ | Волна 2 |
| C. Live post-hoc | E2E покрытие тезисов после dual-join | Нужны `JAZZ_SDK_KEY`, комната, время; дороже и хрупче | Волна 3 |

Почему A дешевле и полезнее сейчас: один batch `systemone` на 3–5 синтетических кейсов из `testdata/protocol/golden/`; только `noul` (покрытие тезиса / выдуманный action); PR smoke без облака; nightly — opt-in при секрете. Semantic ASR и live — после стабилизации scorer’а и порогов.

## 4. Зачем Jev в контуре

Не заменяет WER/CER и live smoke: **дополняет** семантическим/структурным judge.

Паттерн: `state` = синтетический протокол ± эталонные тезисы; `questions` = атомарные `noul`/`choice`/`score`; код сверяет с `expect` (пороги + confidence → `pass` / `fail` / `uncertain`).

## 5. Встраивание

### 5.1. Роли (полная лестница)

| Слой | Роль Jev | Волна |
|------|----------|-------|
| Protocol / LLM | Judge action/decision/hallucination vs golden | **1** |
| Offline ASR | Semantic pass / класс ошибки | 2 |
| Live selftest | Post-hoc по отчёту dual-join (только синтетические эталоны тезисов; **не** сырая запись) | 3 |
| Nightly / hillclimb | Вторичный gate; не рычаг hillclimb | с волны 1 |

### 5.2. Фикстуры и ground truth

- Только синтетика; реальные встречи в Jev **запрещены**.
- Манифесты `evals/jev/<case_id>.json`: state + questions + `expect`.
- Ожидания в git; сырые ответы — history/artifacts.
- Пример:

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

### 5.3. Метрики

- Pass-rate vs `expect`; low confidence → `uncertain`.
- Latency / `input_tokens` / cost в report (без ключей).
- Config: `config/evals.toml` секция `[jev]` — `enabled`, `api_key_env = "TYPESAFE_API_KEY"`, `model = "jev-latest"`, пороги; skip если секрета нет.

### 5.4. Live selftest (волна 3)

- Join по-прежнему `JAZZ_SDK_KEY`.
- В Jev уходит только синтетический эталон тезисов + **синтезированный/обезличенный** текст протокола из пайплайна на фикстуре; не запись комнаты заказчика.

### 5.5. Ночной цикл

| Режим | Jev |
|-------|-----|
| PR smoke | Выкл |
| Nightly | Opt-in: protocol judge (волна 1) |
| Local | `evals loop --jev` |

### 5.6. Секреты

- Только `TYPESAFE_API_KEY` в Cursor / Actions.
- Config хранит имя env, не значение.
- Scrub в логах как у `JAZZ_SDK_KEY`.

## 6. План PR реализации (после merge дизайна)

| Шаг | Содержание |
|-----|------------|
| 1 | Merge этого design (#114) |
| 2 | Клиент System One + unit mock; config `model` / `api_key_env` |
| 3 | 3–5 protocol golden кейсов + scorer `noul` |
| 4 | `evals loop --jev` + nightly opt-in; docs |
| 5 | Пороги + dashboard #108; затем волна 2 (semantic ASR) |

**Этот PR:** только docs (design + backlog). Код Jev — следующие PR.

## 7. Ссылки

- Wikipedia: https://en.wikipedia.org/wiki/Jev_(AI_model)  
- Docs: https://docs.typesafe.ai/introduction/quickstart · https://docs.typesafe.ai/primitives · https://docs.typesafe.ai/api/system-one · https://docs.typesafe.ai/models  
- Blog: https://typesafe.ai/blog/introducing-system-one-models-and-jev  
