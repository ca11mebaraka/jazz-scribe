# Spike: подключение к SaluteJazz (сводка для репозитория)

Дата: 2026-12-04 (research). Обновлено: 2026-12-11.  
Статус: **research complete + live verified** (issue [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) closed; отчёт [`live-join-report-2026-12-04.md`](../verification/live-join-report-2026-12-04.md)).  
ADR: [0001-salutejazz-connection.md](../adr/0001-salutejazz-connection.md) (accepted, with follow-ups).

## Вывод

Рекомендуется **официальный `@salutejs/jazz-sdk-web`** (опционально Electron) в портативном Chromium/Electron/Node. По публичной документации SDK отдаёт раздельные audio `MediaStream` по участникам и события join/leave. Playwright-UI и DIY WebRTC отклонены (ToS / отсутствие открытого протокола).

## Ключ Studio

Заказчик подтвердил наличие приватного ключа проекта SaluteJazz Studio. Значение **не** хранится в репозитории и не передаётся агентам в чат.

| Источник | Правило |
|----------|---------|
| `JAZZ_SDK_KEY` (env) | Основной |
| Файл вне git (gitignore) | Опционально, путь из config |
| Чат / issues / логи / ADR | Запрещено |

При утечке — ротация в Studio (см. runbook).

## Что проверено без живой комнаты (2026-12-04)

- Публичная документация developers.sber.ru / salutejazz
- npm `@salutejs/jazz-sdk-web@26.11.23` (типы: participants, media sources)
- Формат room URL / password / SDK join flow (JWT из SDK key)

## Live verification (выполнено)

Блокер «тестовая комната» для M1 снят. Доказательства:

| Проверка | Статус | Ссылка |
|----------|--------|--------|
| Join комнаты по env (room id / password / serverUrl) | ✅ | [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) closed; [`live-join-report-2026-12-04.md`](../verification/live-join-report-2026-12-04.md) |
| Presence / `--status-only` (длина ключа, без значения) | ✅ | тот же отчёт |
| Non-silent PCM / headless | ✅ (позднее) | #16 / #20 |
| Live ASR transcript | ✅ (позднее) | [`live-asr-whisper-report-2026-12-05.md`](../verification/live-asr-whisper-report-2026-12-05.md) |

Пароль комнаты и значение SDK key — только secrets / session env; в отчёты не писать.

## Follow-up (не блокеры M1 research)

| Тема | Tracker |
|------|---------|
| SDK bot / local participant flags | [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) — **closed** (merged [#214](https://github.com/ca11mebaraka/jazz-scribe/pull/214)); при новом дрейфе SDK — отдельный issue |
| AudioWorklet вместо ScriptProcessor | [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) open |
| Тарифные лимиты SDK / лобби UX | Не отдельный issue; смотреть runbook / field notes |

## Источники (публичные)

См. полный список в ADR и во внутреннем исследовательском отчёте команды (не коммитить секреты). Ключевые: Web SDK overview, working-with-rooms/participants/mediastream, authorization, SDK key, jazz-web-sdk-demo.
