# Data flows

**Status:** proposed (pending ADR)

## Join → incremental transcript

```mermaid
sequenceDiagram
    actor User
    participant Bridge as Jazz Bridge
    participant SJ as SaluteJazz
    participant Pipe as Python Pipeline
    participant Disk as Meeting Store

    User->>Bridge: Start (room URL, password from local secrets)
    User->>Pipe: Start ingest / workers
    Bridge->>SJ: Guest join as visible bot
    SJ-->>Bridge: Roster + per-participant tracks
    Bridge->>Pipe: events (join/leave) + PCM frames
    Pipe->>Disk: append events.jsonl / participants.json
    loop Every segment (VAD / N seconds)
        Pipe->>Pipe: ASR on CPU (per participant queue)
        Pipe->>Disk: append transcript.jsonl / update transcript.md
    end
    SJ-->>Bridge: Meeting end / User stop
    Bridge->>Pipe: shutdown signal
    Pipe->>Pipe: LLM protocol (optional provider)
    Pipe->>Disk: protocol.md (+ metadata)
```

## Artifacts per meeting

Типовая папка `meetings/<meeting-id>/` (пути настраиваются):

| Файл | Содержание |
|------|------------|
| `participants.json` | Состав, вход/выход |
| `events.jsonl` | Журнал событий с метками времени |
| `transcript.md` | Хронологическая лента `[time] Speaker: text` |
| `transcript.jsonl` | Сырые сегменты по участникам |
| `protocol.json` | Структурированный протокол (MeetingProtocol v1) |
| `protocol.md` | Человекочитаемый рендер протокола |
| метаданные запуска | Версия конфига / приложения |

CLI: `python -m jazz_scribe protocol --meeting-id <id> --provider none` (default extractive); local OpenAI-compatible with `--provider openai_compatible --base-url http://127.0.0.1:11434/v1`.

## Privacy notes on flows

- Пароль комнаты и ключи LLM читаются только из локального config/env; не пишутся в транскрипт и issues.
- Внешний LLM получает текст транскрипта только если пользователь явно выбрал облачного провайдера.
- См. [`docs/privacy.md`](../privacy.md).
