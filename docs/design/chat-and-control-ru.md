# Дизайн: чат встречи и команды протоколисту

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design** (код фич не входит в этот документ; реализация — отдельными issues).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Связанные материалы: [`docs/architecture/ipc.md`](../architecture/ipc.md), [`docs/privacy.md`](../privacy.md), [`docs/testing.md`](../testing.md), ADR-0001, [`docs/research/salutejazz-connection.md`](../research/salutejazz-connection.md).

## 1. Цель

1. **Чат встречи → артефакты:** протоколист читает сообщения чата комнаты SaluteJazz и сохраняет их в папке встречи с таймстемпами (`chat.jsonl`, `chat.md`), отражает в `events.jsonl` / протоколе, учитывает автора, правки и ответы.
2. **Управление из чата:** спецкоманды (`/scribe pause|resume|leave|status` и подтверждение выхода) с ответом бота в чат; пауза влияет на захват/ASR; выход завершает сессию.

Язык продукта и документов — русский. Бот остаётся явным участником с именем **«Протоколист (запись)»**.

## 2. Исследование SaluteJazz Web SDK (чат)

Проверено на `@salutejs/jazz-sdk-web@26.11.23` + `@salutejs/jazz-sdk-web-plugins@26.11.23`, публичной документации developers.sber.ru и live headless-probe (см. [`chat-spike-result-ru.md`](chat-spike-result-ru.md), issue #62).

| Возможность | Факт | Примечание |
|-------------|------|------------|
| События текстового чата (входящие) | **Да** через `getChatService(room).event$` → `messageReceived` | На самом `JazzRoom` / в `JazzRoomEvent*` — **нет** |
| Отправка текста в чат | **Да** — `ChatRoomService.sendMessage` | Не `JazzRoom.sendMessage` (его нет в публичном API комнаты) |
| История чата при входе | **Да** — `getMessages()` | Live: пустая комната → `[]`; после send → длина растёт |
| Плагин | **`chatPlugin()`** в `@salutejs/jazz-sdk-web-plugins` | Публичный plugins overview (Audio/Video/Logs) **не упоминает** chat — доки отстают от npm |
| Feature / права | `userInfo.features.chatAvailable`; `canSendMessage` / `canViewMessage` | Live на ключе Studio: `chatAvailable=true`, `canSendMessage=true` |
| Реакции | В доке: `sendReaction`; в types `JazzRoom` 26.11.23 — нет | Есть `activityPlugin` / `setReaction`; не замена текстовому чату |
| Private / edit / delete / reply | **Нет** в типах `ChatMessage` / `ChatEvents` | IPC-типы edit/delete оставить опциональными; v1 адаптер не эмитит |
| Ограничения комнаты | `roomRestrictions.chatAllowed` в types `getDetails` | Live createRoom: restrictions не пришли; опираться на `chatAvailable` + chat permissions |
| Headless | **Подтверждён** | Бандл с plugins — **ESM** (`type=module`); IIFE ломает `import.meta.url` плагинов |
| Внутренний Jitsi/XMPP | `sendMessage` / `xmpp.message_*` в `.d.ts` ядра | **Не использовать** (ADR-0001) |

**Вывод (после spike #62):** штатный путь — **`createJazzWebSdk({ plugins: [chatPlugin()] })` → join → `getChatService(room)`**. Продуктовый live-чат разблокирован; IPC/mock/ACL всё равно нужны для CI и fallback.

## 3. Рекомендуемый подход

### Варианты

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. Только SDK-чат | Ждать/найти официальный chat API | Один канал с участниками | Сейчас API нет → блокер |
| B. CLI/локальный control-plane без чата | `pause`/`leave` через stdin/HTTP localhost | Работает уже сейчас | Не закрывает ТЗ «из чата встречи» |
| **C. ChatTransport + единый command core (рекомендация)** | Абстракция транспорта сообщений; live-адаптер после spike; mock/IPC-инжект в CI; fallback-канал (localhost) с тем же парсером | Продуктовый UX при появлении API; тестируемость; не нарушает ToS | Нужна фаза 0; до неё ответы «в чат» — через mock/fallback |

**Рекомендация: C.** Единый парсер команд и состояние `recording_state` живут в Python; bridge — адаптер ввода/вывода сообщений.

## 4. Архитектура

```mermaid
flowchart LR
  SJ[SaluteJazz room chat]
  Bridge[Jazz Bridge / ChatTransport]
  IPC[IPC v1.1 TCP JSONL]
  Pipe[Python ingest + MeetingPipeline]
  Store[meetings/id artifacts]
  SJ -->|in messages if API| Bridge
  Bridge -->|event chat_* / scribe_*| IPC
  IPC --> Pipe
  Pipe -->|control: reply / pause / leave| IPC
  IPC --> Bridge
  Bridge -->|out messages if API| SJ
  Pipe --> Store
```

### 4.1. Слои

1. **Browser/SDK (`join_host`)** — подписка на входящие сообщения (когда API есть), отправка ответов, disclosure при join.
2. **Bridge Node** — нормализация в IPC; mock-режим инжектит синтетический чат; не парсит бизнес-команды (кроме аварийного `leave` по явному control от Python).
3. **Python pipeline** — запись чата, парсер `/scribe`, ACL, `recording_state`, влияние на PCM/ASR, события, ответы.
4. **Meeting store** — `chat.jsonl`, `chat.md`, зеркало в `events.jsonl`, опционально секция чата в протоколе.

### 4.2. IPC v1.1 (обратно совместимо с v1)

Envelope без изменений: `{"v":1,"type":"...","payload":{}}`.

**Новые/расширенные типы сообщений:**

| `type` | Направление | Назначение |
|--------|-------------|------------|
| `event` | bridge → python | Как сейчас + новые `event.type` (ниже) |
| `pcm_frame` | bridge → python | Без изменений; при `paused` python **отбрасывает** (или bridge останавливает emit — см. §6) |
| `shutdown` | bridge → python | Без изменений |
| `control` | **python → bridge** (новое) | Команды мосту: `chat_send`, `leave_room`, `set_pcm_capture`, `ack` |

Пока транспорт односторонний (bridge пишет в TCP). Для `control` нужен **обратный канал**: тот же TCP с двумя направлениями (readline с обеих сторон) или второй порт. Рекомендация: **один TCP, оба читают/пишут newline-JSON** (уже TCP client у bridge; ingest принимает и шлёт). Версия поля `v` остаётся `1`; несовместимость — только если старый bridge не умеет читать `control` (игнорирует неизвестное / логирует).

**Новые значения `event.type`:**

| type | detail (минимум) |
|------|------------------|
| `chat_message` | `message_id`, `text`, `created_at`, `reply_to_id?`, `is_private?` |
| `chat_message_edited` | `message_id`, `text`, `edited_at` |
| `chat_message_deleted` | `message_id`, `deleted_at` |
| `scribe_command` | `raw`, `command`, `args`, `accepted`, `reason?` |
| `scribe_state` | `recording_state`: `recording` \| `paused` \| `leaving` \| `left` |
| `scribe_reply` | `text`, `in_reply_to_command?` |

Автор команды/сообщения — как у остальных событий: `participant_id` / `participant_name`.

Секреты в кадрах по-прежнему запрещены.

## 5. Артефакты чата

Папка `meetings/<meeting-id>/` дополняется:

### 5.1. `chat.jsonl`

Одна запись = одно сообщение или правка (append-only):

```json
{
  "ts": "2026-12-05T10:15:01Z",
  "message_id": "msg-…",
  "participant_id": "p1",
  "participant_name": "Алиса",
  "text": "текст",
  "reply_to_id": null,
  "kind": "message",
  "edited": false,
  "deleted": false,
  "is_private": false,
  "source": "sdk"
}
```

`kind`: `message` | `edit` | `delete` | `scribe_reply`.  
Приватные сообщения: по умолчанию **не сохранять** (`chat.store_private=false`); если spike покажет, что бот их видит — явно конфигурировать и логировать политику.

### 5.2. `chat.md`

Человекочитаемая лента:

```markdown
# Чат встречи <meeting-id>

[2026-12-05T10:15:01Z] Алиса: текст
[2026-12-05T10:15:30Z] Протоколист (запись): ⏸ запись на паузе
```

Правки: строка с пометкой `(правка)`; удаления — `(удалено)` без тела или с заглушкой.

### 5.3. `events.jsonl`

Каждое входящее/исходящее значимое действие чата и команд — отдельным событием (§4.2). Это источник для аудита паузы/выхода.

### 5.4. Протокол

В `protocol.json` / `protocol.md` — опциональная секция «Чат» (счётчик сообщений, ключевые команды, не полный дамп). Полный текст остаётся в `chat.*`. LLM по умолчанию **не** обязан суммировать весь чат (объём/ПДн); включение — флаг `protocol.include_chat_summary` (default false).

## 6. Состояние `paused` и оркестрация

`recording_state` владеет **Python** (`MeetingPipeline` / live orchestrator).

| Состояние | PCM | Очередь ASR | Чат | События |
|-----------|-----|-------------|-----|---------|
| `recording` | принимаем → сегменты → ASR | обычная | пишем | обычные |
| `paused` | **не** кормим ASR (drop на ingest **или** bridge `set_pcm_capture=off`) | дорабатываем уже взятые сегменты; новые не ставим | **продолжаем** писать чат и команды | `scribe_state` + `scribe_command` |
| `leaving` | stop capture | flush сегментов | ответ о выходе | `scribe_state` |
| `left` | shutdown | finish | — | `meeting_ended` + `shutdown` |

Рекомендация по PCM: python шлёт `control.set_pcm_capture=false` при pause (экономия CPU/IPC); при resume — `true`. Дополнительно ingest игнорирует `pcm_frame` в `paused` (защита от гонок).

Пауза **не** удаляет уже записанный транскрипт. При resume — новые реплики с новыми таймстемпами; разрыв в аудио не «сшивается» искусственно.

`/scribe status` отвечает кратко: состояние, uptime, число участников, факт записи чата (sdk|mock|unavailable).

## 7. Команды

Префикс: сообщение **целиком** (trim) начинается с `/scribe` (регистр аргумента команды — lower-case после нормализации).

| Команда | Действие | Ответ бота (пример) |
|---------|----------|---------------------|
| `/scribe pause` | → `paused` | `⏸ Запись на паузе. /scribe resume — продолжить.` |
| `/scribe resume` | → `recording` | `▶ Запись возобновлена.` |
| `/scribe status` | только статус | `Статус: recording\|paused; …` |
| `/scribe leave` | запрос подтверждения | `Для выхода отправьте: /scribe leave confirm` |
| `/scribe leave confirm` | → `leaving` → leave → shutdown | `Выхожу из встречи. Протокол будет сохранён локально.` |
| иное `/scribe …` | reject | `Неизвестная команда. Доступно: pause, resume, status, leave.` |

Защита от случайных срабатываний:

- только точный префикс `/scribe` (не `скрайб`, не без слэша);
- `leave` — двухшаговый;
- TTL подтверждения leave: **60 с** (иначе снова нужен `/scribe leave`);
- собственные ответы бота **не** парсятся как команды;
- команды логируются всегда (`scribe_command`), даже при ACL deny.

### 7.1. ACL (кто вправе)

Конфиг (illustrative):

```toml
[chat]
enabled = true
store_private = false

[chat.commands]
prefix = "/scribe"
leave_confirm_ttl_seconds = 60
# allow: owner | whitelist | any
allow = "whitelist"
whitelist_names = ["Николай"]  # сравнение: нормализованное display name
whitelist_ids = []             # предпочтительно, если стабильны
```

| Режим | Правило |
|-------|---------|
| `owner` | Только участник с `role=owner` (если SDK отдаёт роль) **или** первый non-bot, помеченный в конфиге как host |
| `whitelist` (**default**) | Display name / id из списка; регистр и пробелы нормализуются |
| `any` | Любой участник (для тестовых комнат; не default для продакшена) |

Deny → ответ в чат (если send доступен): `Команда отклонена: нет прав.` + `accepted=false` в событии.

Имя бота и disclosure не дают участникам скрытой записи: пауза и команды видны в чате и в `events.jsonl`.

## 8. Поведение при реконнекте

- Bridge уже умеет TCP reconnect / room reconnect события (`bridge_reconnected`).
- После реконнекта: `recording_state` **сохраняется** в python (не сбрасывать pause).
- ChatTransport: при появлении API — resubscribe; история «пропущенная за disconnect» — **best effort** (если SDK истории нет, возможны дыры; фиксировать `chat_gap` в events).
- Не дублировать `message_id` при повторной доставке (dedupe по id).
- Disclosure повторно не спамить: не чаще одного раза на сессию meeting-id (флаг в store).

## 9. Приватность и раскрытие

- Display name по умолчанию: **«Протоколист (запись)»** (`JAZZ_BOT_NAME` / `bot.display_name`).
- При успешном `chat_send`: одноразовое disclosure (`bot.disclosure_message`), напр. «Ведётся локальная транскрибация и сохранение чата для протокола.»
- Чат = локальные артефакты, как транскрипт; retention/`meetings purge` распространяется на `chat.*`.
- Не писать пароли/ключи из чата в логи bridge; при записи чата — как есть (организатор предупреждён).
- SDK bot-флаг по-прежнему null (#18/#54) — раскрытие только именем + сообщением.

## 10. Тестирование

| Уровень | Что |
|---------|-----|
| Unit | Парсер команд, ACL, TTL leave confirm, нормализация имён |
| Unit store | append `chat.jsonl` / render `chat.md`, edit/delete |
| Mock-bridge | Инжект `chat_message` + ожидаемые `control.chat_send` / `scribe_state` без SDK |
| Pipeline | pause: pcm ignored; resume: pcm again; leave confirm → shutdown |
| Live (после spike) | Чеклист: входящее сообщение → файлы; команда pause видна участникам; leave confirm выводит бота |

CI не требует живой комнаты. Live — отдельный verification report под `docs/verification/`.

## 11. Фазы реализации (issues)

Порядок: **0 → 1 → 2…**; 3–5 можно частично параллелить после 1–2.

| Фаза | Содержание | DoD |
|------|------------|-----|
| **0. Spike SDK chat** | Живой probe: есть ли способ **официально** получить/отправить текст чата в headless join; зафиксировать API/ограничения/историю | **Done (#62):** go через `chatPlugin` — [`chat-spike-result-ru.md`](chat-spike-result-ru.md) |
| **1. IPC + control channel** | Спека ipc.md v1.1, encode/decode `control`, двунаправленный TCP | Юнит-тесты транспорта |
| **2. Chat store** | `chat.jsonl`/`chat.md` + events mirror | Симулятор пишет фикстурный чат |
| **3. Command parser + ACL** | Чистый модуль + конфиг | Юнит-тесты без bridge |
| **4. Pause/resume orchestration** | Состояние, PCM gate, события | Mock-bridge интеграция |
| **5. Leave/status + replies** | Confirm flow, `chat_send` / fallback log | Mock + (если go) live |
| **6. Docs** | privacy, runbook, user-guide, config | Ссылки на этот дизайн |

Spike = **go** (`chatPlugin`). Фазы 1–6 идут по плану; #67 включает live `chat_send` через `getChatService`. Fallback localhost остаётся запасным UX (CI / `chatAvailable=false`). Edit/delete/private в SDK отсутствуют — урезать ожидания в #64 v1.

## 12. Риски и открытые вопросы

1. **Docs↔npm расхождение по `chatPlugin`** — mitigated spike #62; следить за breaking changes plugins.
2. Стабильность `participant_id` / имён для whitelist при реконнекте.
3. Приватные сообщения и вложения (файлы) — out of scope v1, кроме явного флага.
4. Двунаправленный TCP vs второй порт — выбрать в issue фазы 1 (рекомендация: один сокет).
5. Нужен ли ADR на IPC v1.1 — да, короткий follow-up при реализации фазы 1.

## 13. Вне scope этого дизайна

- Реализация кода фич (отдельные PR по issues).
- UI scraping чата SaluteJazz.
- Electron UX / Authenticode.
- Изменение ASR-моделей.

## 14. Ссылки на трекер

| Issue | Тема |
|-------|------|
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | Epic: чат встречи и команды протоколисту |
| [#62](https://github.com/ca11mebaraka/jazz-scribe/issues/62) | Spike: capability probe текстового чата SDK |
| [#63](https://github.com/ca11mebaraka/jazz-scribe/issues/63) | IPC v1.1 + control channel |
| [#64](https://github.com/ca11mebaraka/jazz-scribe/issues/64) | Артефакты `chat.jsonl` / `chat.md` |
| [#65](https://github.com/ca11mebaraka/jazz-scribe/issues/65) | Парсер `/scribe` + ACL |
| [#66](https://github.com/ca11mebaraka/jazz-scribe/issues/66) | Pause/resume orchestration |
| [#67](https://github.com/ca11mebaraka/jazz-scribe/issues/67) | Leave/status + ответы бота |
| [#68](https://github.com/ca11mebaraka/jazz-scribe/issues/68) | Документация privacy/runbook/user-guide |

Актуальная доска также в [`docs/backlog.md`](../backlog.md).
