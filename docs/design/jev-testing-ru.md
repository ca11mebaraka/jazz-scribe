# Дизайн: JEV в тестировании jazz-scribe

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design / ждём ответа заказчика** — без реализации и без слияния до подтверждения, что такое JEV.  
Issue: [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`selftest-ru.md`](selftest-ru.md), ADR [`0003-llm-provider-layer.md`](../adr/0003-llm-provider-layer.md), эпик eval [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

## 1. Что искали

В репозитории (`docs/`, `backlog.md`, Issues/PRs, код) **упоминаний «JEV» / «jev» нет**.  
В публичной документации SaluteJazz / Sber Developers отдельного продукта или API с именем **JEV** тоже не найдено.

Заказчик: *«продумай, как для тестирования нам пригодится JEV, у меня есть api key»*.  
Ключ в репозиторий и чат **не** кладём — только Cursor Secrets / Actions Secrets после подтверждения имени переменной.

## 2. Кандидаты (ничего не утверждаем как факт)

| # | Кандидат | Что это | Почему подходит / нет | Уверенность |
|---|----------|---------|------------------------|-------------|
| **A** | **TypeSafe Jev (JEV)** | Модель класса System One (`POST https://api.typesafe.ai/v1/systemone`): на входе `state` (текст/JSON), на выходе типизированные решения `choice` / `score` / `noul` / `box` с калиброванными вероятностями. Auth: `Authorization: Bearer <API_KEY>` (в доках — `TYPESAFE_API_KEY`). | Прямо заточена под оценку/скоринг; есть API key; в RU-источниках пишут и «Jev», и «JEV»; доклад про «JEV-класс» на ГигаКонф 2026. **Лучше всего стыкуется с формулировкой заказчика про тестирование + api key.** | Высокая как гипотеза, **не подтверждена заказчиком** |
| **B** | **SaluteJazz API / SDK key** | Уже используется как `JAZZ_SDK_KEY` (ключ Studio → транспортный JWT → access token → `createRoom` и join). | Уже есть в live selftest; в публичных доках **не** называется JEV; «api key» обычно говорят про Bearer-ключ, а Studio key — отдельный артефакт. | Низкая (скорее путаница имён) |
| **C** | **Внутренний Jazz Events / journal / eval API Сбера** | Гипотетический сервис событий/журнала встреч. | В открытых docs/API справочниках имени JEV нет; без ссылки/спеки заказчика проверить нельзя. | Очень низкая без данных |
| **D** | **Другое** (GigaChat, SaluteSpeech, внутренний стенд и т.п.) | Свой API key, но другое имя продукта. | Возможно, если «JEV» — внутренний ярлык команды. | Неизвестно |

**Итог раздела:** однозначно определить не удалось. Рабочая гипотеза для плана ниже — **кандидат A (TypeSafe Jev)**; ветки B/C — только после уточнения.

## 3. Вопросы заказчику (блокеры до кода)

1. **Что такое JEV у вас?** TypeSafe Jev (`api.typesafe.ai`) / SaluteJazz SDK / другой URL/продукт?
2. Если TypeSafe: подтвердите endpoint (`https://api.typesafe.ai/v1/systemone`) и модель (`jev-latest` / pin `jev-1.14.x`).
3. **Имя секрета** в Cursor / GitHub Actions? Кандидат: `TYPESAFE_API_KEY` (как в доках TypeSafe). Не присылайте значение ключа в чат.
4. Разрешена ли передача **синтетических** транскриптов/протоколов во внешний API? (privacy.md / локальный режим).
5. Цель JEV в тестах: judge качества протокола / semantic-скоринг ASR / классификация регрессий / что-то ещё?
6. Бюджет: nightly opt-in или каждый PR? Лимиты RPS / токенов?

## 4. Как встроить в тестирование (гипотеза A — TypeSafe Jev)

Не заменяет WER/CER и live smoke: **дополняет** семантическим/структурным judge там, где строковый align недостаточен.

### 4.1. Роли JEV

| Слой | Роль JEV | Что остаётся без JEV |
|------|----------|----------------------|
| Offline ASR (`evals loop`) | Опциональный semantic pass: «гипотеза передаёт смысл эталона?» (`noul`/`score`) на худших WER-кейсах | WER/CER/RTF, golden, promote/rollback |
| Protocol / LLM (ADR 0003) | Judge: JSON-валидность уже в CI; JEV — F1-like по action items / decisions / hallucination (`choice`/`noul`/`score`) vs golden protocol | Schema + extractive fallback |
| Live selftest | Не в hot path join; post-hoc: по отчёту dual-join — «протокол покрывает эталонные тезисы?» | dual-join, latency/loss, WER live |
| Nightly / hillclimb | Вторичная метрика (gate «нет semantic-регрессии») рядом с primary WER; **не** рычаг hillclimb сам по себе | primary WER на golden |

### 4.2. Фикстуры и ground truth

- Переиспользовать корпуса selftest / `testdata/protocol/golden/` (синтетика, без ПДн).
- Для JEV-кейсов добавить рядом манифест вопросов, например `evals/jev/<case_id>.json`:
  - `state` = гипотеза ASR **или** сгенерированный протокол + (опционально) эталон в инструкциях;
  - `questions` = атомарные проверки (да/нет покрытие тезиса, score полноты, choice класса ошибки).
- Эталонные **ожидания** (какая ветка `choice`, порог `score`) хранить в репозитории; ответы JEV — в `evals/history/` / artifacts, не в git как «истину».
- JEV **не** генерирует эталоны текста (модель без string generation) — ground truth пишем мы.

### 4.3. Метрики

- Согласованность с эталоном вопросов (accuracy / calibration по confidence).
- Доля «JEV fail при WER pass» и наоборот — сигнал на новые фикстуры.
- Latency / token usage / cost per nightly (логировать в report, без ключей).
- Пороги в `config/evals.toml` (секция `jev`), skip если секрета нет.

### 4.4. Live selftest

- JEV не нужен для создания комнаты (это `JAZZ_SDK_KEY` + `createRoom`).
- После live smoke: при наличии секрета JEV — прогнать judge по `selftest-report` + эталонным тезисам корпуса; при отсутствии — `skipped: no_jev_secret`.

### 4.5. Ночной цикл

| Режим | JEV |
|-------|-----|
| PR smoke | Выкл (детерминизм, без облака) |
| Nightly full | Opt-in: после offline ASR (+ optional live smoke) — batch `systemone` по выбранным кейсам ≤ `target_tier` |
| Local deep | Явный флаг CLI, например `evals loop --jev` |

Артефакты: строки в `evals/history/<run_id>.jsonl` с `kind: jev`, сводка в markdown-отчёте и (по возможности) dashboard [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

### 4.6. Секреты и зависимости

- Только env / Cursor Secrets / Actions Secrets.
- Имя переменной — **после ответа заказчика**; в коде читать имя из config (`api_key_env`), не хардкодить значение.
- Облачный вызов — **не default**; локальный режим без JEV остаётся полным для WER/CER/selftest.
- Privacy: в запросы только синтетика/анонимные фикстуры; scrub ключей в логах как у `JAZZ_SDK_KEY`.

## 5. Если окажется кандидат B (SaluteJazz API)

Тогда «JEV» не нужен как отдельный judge: усиливаем уже существующий live selftest / `createRoom` (стабильность SDK, комнаты на nightly). Отдельный дизайн-файл не меняет продукт TypeSafe; уточнение заказчика закрывает ветку.

## 6. План PR после подтверждения (не сейчас)

| Шаг | Содержание |
|-----|------------|
| 0 | Ответ заказчика на §3 + секрет с согласованным именем |
| 1 | Design freeze (этот файл → статус accepted) + issue |
| 2 | Тонкий клиент JEV + unit с mock HTTP; config `api_key_env` |
| 3 | 3–5 protocol/ASR semantic кейсов + scorer поверх ответов |
| 4 | Hook в `evals loop` / nightly opt-in; docs в `testing.md` / user-guide |
| 5 | Пороги + строка в dashboard #108 |

**Сейчас:** только этот дизайн + строка в `docs/backlog.md`. Реализацию и merge **не** начинать до ответа.

## 7. Ссылки

- TypeSafe Jev models: https://docs.typesafe.ai/models  
- Quick start / `TYPESAFE_API_KEY`: https://docs.typesafe.ai/introduction/quickstart  
- System One API: https://docs.typesafe.ai/api/system-one  
- SaluteJazz API (для контраста, не JEV): https://developers.sber.ru/docs/ru/jazz/api/overview  
- Доклад «JEV: долгожданная революция или хайп» (ГигаКонф 2026): https://networkly.app/event/6967/talk/675  
