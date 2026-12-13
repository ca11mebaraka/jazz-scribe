# Дизайн: Jev (TypeSafe) в тестировании jazz-scribe

Дата: 2026-12-05 (Europe/Moscow); приёмка релиза обновлена **2026-12-10**; сверка статуса **2026-12-13**.  
Статус: **implemented** — код в `src/jazz_scribe/jev/`; protocol judge на синтетических golden; CLI `--jev` opt-in для локального/nightly; **релизный гейт обязателен** для **v0.1.34 / v0.1.35** (и далее): без зелёного Jev acceptance приёмка релиза неполная.  
Issue [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) — **closed** (исторический заголовок «ждём уточнения» устарел; уточнения получены, волна 1 влита). Задача #26 / SAV-127.  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`selftest-ru.md`](selftest-ru.md), [`jev-acceptance-gate-ru.md`](jev-acceptance-gate-ru.md), ADR [`0003-llm-provider-layer.md`](../adr/0003-llm-provider-layer.md), эпик eval [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

## 1. Определение (подтверждено)

Источник заказчика: [Jev (AI model) — Wikipedia](https://en.wikipedia.org/wiki/Jev_(AI_model)) (статья с VM **доступна**). Доки TypeSafe: [Quick start](https://docs.typesafe.ai/introduction/quickstart), [Primitives](https://docs.typesafe.ai/primitives), [System One API](https://docs.typesafe.ai/api/system-one), [Models](https://docs.typesafe.ai/models), [анонс](https://typesafe.ai/blog/introducing-system-one-models-and-jev).

**Jev** — проприетарная дискриминативная модель TypeSafe AI (класс System One). Не генерирует текст: на входе `state` + типизированные `questions`, на выходе распределения вероятностей и производные `choice` / `score` / `noul` / `confidence` (и экспериментальный `box` для изображений в 1.14). Обучение — RLCD на синтетике; выход рассчитан на потребление кодом, не человеком.

| Параметр | Значение |
|----------|----------|
| Канал в этом проекте | **Selectel AI Gateway** (`TYPESAFE_API_KEY` = ключ Selectel, префикс `sk-sl-…`) |
| Рабочий endpoint | `POST https://api.selectel.ru/aig/v1/decisions` |
| Формат тела | TypeSafe-native: `state` (string) + `questions` (**object** keyed by name), типы `noul` / `choice` / `score` |
| Auth | `Authorization: Bearer <TYPESAFE_API_KEY>` |
| Модель (config) | default `~typesafe/jev-latest` → резолвится в `typesafe/jev-1.14` |
| Не работает | `POST …/chat/completions` → **422** `model_inactive` («use /v1/decisions»); `…/systemone` на Selectel → **404**; прямой `api.typesafe.ai` с Selectel-ключом → **401** |
| Типы вопросов | `noul`, `choice`, `score`; `box` — вне scope первой волны |
| Параллелизм | все вопросы в одном запросе независимы; зависимость → второй запрос в коде |
| Latency (замерено) | ~0.7–1.3 s на простых кейсах через Selectel (SSL к `api.selectel.ru` иногда таймаутит — retry) |

Это **не** SaluteJazz SDK (`JAZZ_SDK_KEY`) и не Jazz Events API. **Не** чат-модель: формат — вероятностный decision/judge.

## 2. Решения заказчика (2026-12-05)

| Тема | Решение |
|------|---------|
| Имя секрета | `TYPESAFE_API_KEY` |
| Privacy | **Синтетические** фикстуры — можно; **реальные записи/транскрипты встреч** — нельзя |
| Pin модели | Не фиксируем жёстко; версия/алиас — поле в config |
| Первая волна | Protocol judge на синтетических golden |

## 3. Smoke API (2026-12-05, VM cloud agent)

Egress: **allow-all** (без блокировок доменов). Секрет `TYPESAFE_API_KEY` **присутствует** (длина 57; значение не логировалось).

| Вызов | HTTP | Итог |
|-------|------|------|
| `GET /aig/v1/models` | 200 | В каталоге: `typesafe/jev-1.14` (aliases: `typesafe/jev-latest`, `~typesafe/jev-latest`), `output_modalities: ["decisions"]`; также `typesafe/jev-1.13` |
| `POST /aig/v1/chat/completions` model=`~typesafe/jev-latest` | **422** | `model_inactive`: not available for chat completions; use `/v1/decisions` |
| `POST /aig/v1/decisions` с `input` + questions[] | 400 | `missing_field: state`; затем `questions` must be object |
| `POST /aig/v1/decisions` TypeSafe body (`state` + questions map, `noul`) | **200** | `model=typesafe/jev-1.14`, `answers.<name>.noul`, `usage` (tokens+cost) |
| `POST /aig/v1/systemone` | 404 | Unknown route |
| `POST https://api.typesafe.ai/v1/systemone` | 401 | Selectel-ключ не принимается |

Пример успешного тела (без ключа):

```json
{
  "model": "~typesafe/jev-latest",
  "state": "{\"reference_actions\":[\"…\"],\"protocol\":{\"actions\":[\"…\"]}}",
  "questions": {
    "covers_demo": {"type": "noul", "instructions": "…"},
    "hallucinated_extra": {"type": "noul", "instructions": "…"}
  }
}
```

Фрагмент ответа judge-smoke: `covers_demo.noul=0.99`, `hallucinated_extra.noul=0.04`, `usage.total_tokens≈397`, latency ≈1.1 s. **Формат подходит** для судьи протоколов (§5).

## 4. Первая волна и приёмка релиза

**Protocol judge на синтетических golden** (`evals loop --jev`).

| Контур | Jev |
|--------|-----|
| Локальный CLI / PR CI smoke | opt-in `--jev`; без ключа — skip |
| Nightly `evals-nightly.yml` | best-effort `--jev`; skip без ключа |
| **Приёмка релиза** (`jev-acceptance.yml`) | **обязательный** гейт на релизном PR и тегах `v*`; нет ключа → job **красный** (не skip) |

Локальные ASR/offline решения eval loop остаются первичными; Jev — semantic gate. Без зелёного Jev acceptance приёмка релиза **не выполнена** (решение владельца 2026-12-10). Детали: [`jev-acceptance-gate-ru.md`](jev-acceptance-gate-ru.md).

## 5. Встраивание (реализовано)

| Компонент | Путь |
|-----------|------|
| Клиент decisions | `src/jazz_scribe/jev/client.py` |
| Scorer `noul` | `src/jazz_scribe/jev/score.py` |
| Judge runner | `src/jazz_scribe/jev/judge.py` |
| Config | `config/evals.toml` → `[jev]` |
| Кейсы | `evals/jev/*.json` (только синтетика) |
| CLI | `evals loop --jev` (skip без ключа) |
| Тесты | `tests/test_jev_judge.py` (mock HTTP) |
| Nightly | `.github/workflows/evals-nightly.yml` передаёт `TYPESAFE_API_KEY` + `--jev` (best-effort) |
| Release acceptance | `.github/workflows/jev-acceptance.yml` — обязательный гейт; fail без ключа |

PR smoke **без** `--jev` (облако не нужно для обычного CI). Релизный PR / тег `v*` — отдельно через `jev-acceptance.yml`.

## 6. План дальше

| Шаг | Содержание |
|-----|------------|
| ✓ | Design + Selectel smoke + wave 1 protocol judge (`src/jazz_scribe/jev/`) |
| ✓ | Релизный гейт Jev обязателен (v0.1.34+, workflow `jev-acceptance.yml`) |
| Далее | Пороги/dashboard #108; волна 2 semantic ASR; волна 3 live post-hoc (только синтетические эталоны) |

## 7. Ссылки

- Wikipedia: https://en.wikipedia.org/wiki/Jev_(AI_model)  
- Docs: https://docs.typesafe.ai/introduction/quickstart · https://docs.typesafe.ai/primitives · https://docs.typesafe.ai/api/system-one · https://docs.typesafe.ai/models  
- Blog: https://typesafe.ai/blog/introducing-system-one-models-and-jev  
- Selectel AI Gateway: `https://api.selectel.ru/aig/v1`  
