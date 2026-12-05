# Spike #62: текстовый чат SaluteJazz через Web SDK (результат)

Дата: 2026-12-05 (Europe/Moscow).  
Пакеты: `@salutejs/jazz-sdk-web@26.11.23`, `@salutejs/jazz-sdk-web-plugins@26.11.23`.  
Связь: [#62](https://github.com/ca11mebaraka/jazz-scribe/issues/62), дизайн [`chat-and-control-ru.md`](chat-and-control-ru.md).

## Вывод: **да (частично по документации)**

Официальный путь для текстового чата **есть**, но не на `JazzRoom` напрямую, а через плагин **`chatPlugin` / `getChatService`** из `@salutejs/jazz-sdk-web-plugins`. Live headless-probe (Playwright + system Chrome, join через `createSdkToken`) подтвердил приём/отправку и историю.

Публичная страница plugins overview по-прежнему перечисляет только Audio / Video pool / Logs — **доки отстают от npm**. Это не reverse engineering: символы экспортированы из официального пакета той же версии, что SDK и demo.

## Факты

| Вопрос | Результат |
|--------|-----------|
| Входящие сообщения | **Да** — `getChatService(room).event$` → `messageReceived` (+ `messageSent`, `messageStatus`) |
| Отправка от протоколиста | **Да** — `sendMessage(text, id?)` |
| История при входе | **Да** — `getMessages()` → `ChatMessage[]` (на пустой новой комнате `0`, после send → `1`) |
| На самом `JazzRoom` | **Нет** `sendMessage` / chat-событий в `JazzRoomEvent*` |
| `roomRestrictions.chatAllowed` | В types `getDetails` есть; в live createRoom-ответе restrictions не пришли (`null`) |
| Feature flag | `userInfo.features.chatAvailable === true` (на ключе Studio в env агента) |
| Права | `ChatPermissions.canSendMessage`; в `userPermissions` также `canSendMessage`, `canViewMessage`, `canSendReaction` |
| Реакции | В доке `sendReaction` на `JazzRoom`; в types **26.11.23** на `JazzRoom` **нет** (есть `activityPlugin` / `JazzActivity.setReaction`) — не замена чату |
| Private / edit / delete | В публичных типах `ChatEvents` / `ChatMessage` **нет** `isPrivate`, edit, delete, reply_to |
| Headless | **Работает**. Бандл плагинов нужен **ESM** (`type=module`): IIFE ломается на `import.meta.url` (wasm/workers плагинов) |
| Гость без SDK-токена | **Не проверен** отдельно; мост протоколиста идёт путём `loginBySdkToken` (не anonymous guest) |
| Комната заказчика | `JAZZ_ROOM_ID` / `JAZZ_ROOM_URL` / password в env **отсутствовали**; probe создал временную комнату через `conferences.createRoom` и сразу `leave({ endConference: true })` |

### API `ChatRoomService` (из `plugins` `.d.ts`)

```ts
getChatService(room): {
  event$: Observable<ChatEvents>; // messageReceived | messageSent | messageStatus | permissions*
  sendMessage(text: string, id?: string): Promise<void>;
  getMessages(): Promise<ChatMessage[]>; // id, timestamp, text, participantId, participantName?
  permissions: { canSendMessage: Atom<boolean> };
  rolePermissions: Atom<...>;
  changePermission(...): Promise<void>;
}
```

Внутренний Jitsi `sendMessage` / `xmpp.message_received` в `.d.ts` ядра **не использовать** (ADR-0001).

### Live probe (без секретов в логе)

- Env: `JAZZ_SDK_KEY` присутствует (длина только); room URL/id — нет.
- Скрипты: `bridge/scripts/chat_spike_host.mjs`, `bridge/scripts/run_chat_spike.mjs`.
- Фазы: init+`chatPlugin` → token → `createRoom` → join `connected` → `getChatService` → `getMessages` (0) → `sendMessage` ok → события `messageSent` / `messageStatus` / `messageReceived` → history 1 → leave.
- `JazzRoom` keys: без `sendMessage` / `sendReaction` (как в types).

## Исправление к дизайну §2

Ранее: «плагины — чата нет», «штатный путь не подтверждён».  
Теперь: штатный путь = **`chatPlugin` + `getChatService`**; обновлять §2 и план фаз.

## Рекомендации по #63–#68

| Issue | Что менять в плане |
|-------|--------------------|
| **#63** IPC v1.1 | **Без блокера.** Делать как спроектировано. Live-поля: `message_id`←`id`, `text`, `created_at`←`timestamp`, автор из `participantId`/`participantName`. Edit/delete/private — опциональные типы IPC оставить, адаптер v1 их не эмитит. |
| **#64** chat artifacts | **Упростить v1:** только create (без edit/delete/reply в SDK). `source: "sdk-chat-plugin"`. Private не сохраняем (API не отдаёт). |
| **#65** `/scribe` + ACL | **Без изменений** ядра; ACL по `participantId`/`participantName` из chat payload. |
| **#66** pause/resume | **Без изменений**; чат писать и в `paused`. |
| **#67** leave/status + replies | **Go для live `chat_send`:** зависимость `@salutejs/jazz-sdk-web-plugins`, в `createJazzWebSdk({ plugins: [chatPlugin()] })`, бандл **ESM** (или отдельный chat-бандл), `getChatService` после `room.ready()`. Fallback localhost оставить как запасной UX. Disclosure через `sendMessage`. |
| **#68** docs | Описать `chatPlugin`, расхождение docs↔npm, ESM/headless, `chatAvailable`, отсутствие private/edit. |

**Epic #61:** live-чат комнаты **разблокирован** при наличии `chatAvailable` на проекте Studio; mock/IPC по-прежнему нужны для CI.

## Что нужно от заказчика (опционально)

Для повторной проверки на **их** UI-комнате (не обязательно для go): секреты Cursor `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD` или `JAZZ_ROOM_URL` (не в чат). Для продукта достаточно ключа Studio с `chatAvailable` (уже true на текущем ключе).

## Out of scope этого spike

Код фич моста/пайплайна; UI scrape; использование внутреннего Jitsi/XMPP API.
