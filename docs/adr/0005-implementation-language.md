# Язык реализации и разделение процессов (bridge + pipeline)

- Status: accepted
- Date: 2026-12-04
- Accepted: 2026-12-04 (customer: portable Python/Node/Chromium OK; aligns with ADR-0004; PR #5)
- Deciders: архитектор, координатор; заказчик (рантаймы в профиле)
- Tags: m1, architecture, python, node
- Related: ADR-0001, ADR-0003, ADR-0004

## Context and Problem Statement

SaluteJazz Web SDK живёт в JS/браузерном контексте; ASR (GigaAM / faster-whisper) и LLM-оркестрация естественно ложатся на Python. Нужно зафиксировать split до продуктового кода M2.

## Decision Drivers

- Минимальное трение с официальным Web SDK
- Зрелые Python-библиотеки для ASR/LLM
- Portable упаковка без admin (ADR-0004)
- Чёткий IPC-контракт (PCM frames + participant events)

## Considered Options

1. **Python + Node/Chromium bridge** (SDK в Node/Electron или bundled browser; pipeline в Python)
2. **Только Node/TypeScript** end-to-end
3. **Только Python** + Playwright против UI

## Decision Outcome

Chosen option: **Option 1**.

- **Bridge (JS):** join через `@salutejs/jazz-sdk-web`, события участников, захват PCM, уведомление о записи.
- **Pipeline (Python package `jazz_scribe`):** VAD/ASR, transcript store, LLM protocol, CLI.
- **IPC:** продуктовый канал — **TCP newline-JSON duplex** (IPC v1.1, ADR-0006); framing совместим со stdio. WebSocket — возможное расширение envelope, не текущий default.
- Секреты (`JAZZ_SDK_KEY`, пароль комнаты, LLM keys) читает тот процесс, которому они нужны; не логировать.

### Consequences

- Good: лучший fit для SDK и ASR экосистем
- Bad: два рантайма в zip (см. ADR-0004)
- Neutral: Electron shell не выбран; shipped = Node + Playwright Chromium


## Links

- Architecture: [docs/architecture/](../architecture/)
