# Spike: подключение к SaluteJazz (сводка для репозитория)

Дата: 2026-12-04. Статус: research complete (docs-only); **live join — pending** тестовой комнаты.  
ADR: [0001-salutejazz-connection.md](../adr/0001-salutejazz-connection.md).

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

## Что проверено без живой комнаты

- Публичная документация developers.sber.ru / salutejazz
- npm `@salutejs/jazz-sdk-web@26.11.23` (типы: participants, media sources)
- Формат room URL / password / SDK join flow (JWT из SDK key)

## Pending (нужна тестовая комната + ключ в секретах Cursor у заказчика)

- [ ] Join произвольной UI-комнаты по ссылке/паролю
- [ ] Два PCM без кросс-тока при одновременной речи
- [ ] `serverUrl`, лобби, отображаемое имя бота
- [ ] Лимиты тарифа SDK

Пароль комнаты — только локальный env/config пользователя; в отчёты не писать.

## Источники (публичные)

См. полный список в ADR и во внутреннем исследовательском отчёте команды (не коммитить секреты). Ключевые: Web SDK overview, working-with-rooms/participants/mediastream, authorization, SDK key, jazz-web-sdk-demo.
