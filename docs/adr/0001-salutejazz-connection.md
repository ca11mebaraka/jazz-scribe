# Подключение к SaluteJazz и захват раздельных аудиодорожек

- Status: proposed
- Date: 2026-12-04
- Deciders: архитектор, инженер интеграции SaluteJazz, координатор; заказчик — тариф/ключ SDK и тестовая комната
- Tags: m1, salutejazz, webrtc, sdk, secrets
- Consulted research: [docs/research/salutejazz-connection.md](../research/salutejazz-connection.md), внутренний spike `internal/spike-salutejazz.md`

## Context and Problem Statement

jazz-scribe должен входить в комнату SaluteJazz как явный участник-протоколист, получать события состава участников и **раздельные** аудиодорожки для локального ASR на CPU — без прав администратора на Windows.

Нужно выбрать поддерживаемый вендором способ join + захвата media, и зафиксировать, как хранится секрет ключа Studio SDK.

## Decision Drivers

- Официальный / легитимный путь относительно оферты SaluteJazz (без reverse engineering и без запрещённой UI-автоматизации)
- Раздельные `MediaStream` / PCM per participant (без диаризации)
- События join/leave/update
- Windows 10/11 без admin; портативный браузерный/Electron-рантайм
- Публичный репозиторий: секреты не в git, issues, логах, транскриптах
- Заказчик уже имеет приватный ключ проекта SaluteJazz Studio; значение **не** передаётся в чат агентам — только через секреты окружения Cursor / локальный env пользователя

## Considered Options

1. **Официальный Web SDK** (`@salutejs/jazz-sdk-web`, опционально Electron) + захват PCM через AudioWorklet → мост в Python
2. **Playwright / headless UI** на `salutejazz.ru` с перехватом WebRTC
3. **Прямой DIY WebRTC-клиент** без SDK
4. Только облачные транскрипции REST API вендора (не закрывает ТЗ)

## Decision Outcome

Chosen option: **Option 1 — официальный Web SDK**, because документация подтверждает per-participant audio (`getParticipantMediaSource` / `addTrack`), события участников и bot-aware типы; путь согласуется с лицензией SDK; упаковывается без admin.

Playwright-UI и DIY WebRTC — out of scope (ToS / reverse engineering). REST-транскрипции вендора — опциональный эталон качества, не основной пайплайн.

### Credentials: `JAZZ_SDK_KEY`

- Единственный штатный источник ключа Studio: переменная окружения **`JAZZ_SDK_KEY`**.
- Опционально: путь к файлу **вне репозитория** (например `%LOCALAPPDATA%\jazz-scribe\secrets\jazz_sdk_key` или пользовательский путь из config), читаемый только локально; каталог/шаблоны имён таких файлов перечислены в `.gitignore`.
- Значение ключа **запрещено** коммитить, логировать, писать в issues/PR/ADR/отчёты, класть в транскрипты и `meetings/`.
- В Cursor Cloud / CI ключ задаётся как секрет окружения владельцем (заказчик добавляет сам); агенты и чат ключ не запрашивают и не принимают.
- При любой утечке или подозрении на компрометацию ключ **ротируется** в SaluteJazz Studio; старый ключ отзывается. Процедура — в runbook.
- Транспортный JWT / access token для SDK выводятся из ключа в рантайме и тоже не персистятся в git.

### Consequences

- Good: легитимный API, раздельные дорожки на бумаге, явный bot-участник
- Bad: нужен тариф/ключ SDK; join «чужой» UI-комнаты ещё не подтверждён live
- Neutral: тестовая комната и пароль пока отсутствуют — проверки join/PCM помечены **pending**

### Pending live verification (блокирует `accepted`)

Без тестовой комнаты и без подстановки секрета в этой среде:

1. Join комнаты по `conferenceId` + password с ключом Studio заказчика
2. Два одновременных говорящих → два независимых PCM
3. Стабильный `serverUrl` для cloud
4. Отображаемое имя бота / признак bot

Если SDK не пускает в произвольную ссылку заказчика — эскалация заказчику с вариантами (комнаты через API; вендорская транскрипция; партнёрский доступ).

## Pros and Cons of the Options

### Option 1 — Web SDK

- Good: документированные tracks и participants; ToS-совместимо при ключе
- Bad: коммерческая лицензия SDK; зависимость от Studio key
- Neutral: нужен browser/Electron runtime в portable-сборке

### Option 2 — Playwright UI

- Good: теоретически без SDK key
- Bad: хрупко; пользовательское соглашение запрещает автоматизированный сбор из ПО
- Neutral: только с явным письменным разрешением заказчика как аварийный research

### Option 3 — DIY WebRTC

- Good: полный контроль
- Bad: протокол не публичен; reverse engineering запрещён
- Neutral: —

### Option 4 — Vendor REST transcriptions

- Good: простота
- Bad: нет live per-track ASR и локального CPU-пайплайна
- Neutral: useful as quality baseline

## Links

- Epic: [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3)
- Related: ADR-0004 (packaging), ADR-0005 (language split)
- Runbook: [docs/runbook/README.md](../runbook/README.md) (ротация ключа)
- Config: [docs/config/README.md](../config/README.md)
