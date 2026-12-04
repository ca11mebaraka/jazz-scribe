# Architecture (C4)

Предлагаемая архитектура **jazz-scribe** до принятия ADR. Статус: **proposed** — детали join-пути, ASR и LLM фиксируются в [`docs/adr/`](../adr/README.md).

## Диаграммы

| Уровень | Файл |
|---------|------|
| Context (C1) | [`context.md`](context.md) |
| Containers (C2) | [`containers.md`](containers.md) |
| Components (C3) | [`components.md`](components.md) |
| Data flows | [`data-flows.md`](data-flows.md) |
| IPC v1 | [`ipc.md`](ipc.md) |

## Краткое предложение

Портативное приложение под Windows (без админ-прав):

1. **Мост к SaluteJazz** — Node/Electron или Chromium + Web SDK: вход в комнату, события участников, раздельные аудиодорожки.
2. **Python-пайплайн** — VAD/сегментация, ASR на CPU, инкрементальная запись транскрипта, LLM-протокол, локальное хранилище `meetings/`.

Связь моста и пайплайна — локальный канал (WebSocket или stdio) с PCM и событиями. Окончательный выбор стека — ADR после spike M1.
