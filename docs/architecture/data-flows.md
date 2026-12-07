# Data flows

**Статус:** поставлено (v0.1.21). Live sequence — в [`README.md`](README.md#поток-live-встречи).

## Join → incremental transcript

```mermaid
sequenceDiagram
    actor User
    participant Bridge as Jazz Bridge
    participant SJ as SaluteJazz
    participant Pipe as Python Pipeline
    participant Disk as Meeting Store

    User->>Bridge: live spawn (secrets from .env)
    User->>Pipe: serve-ingest + pipeline
    Bridge->>SJ: Guest join (visible bot)
    SJ-->>Bridge: Roster + per-participant tracks
    Bridge->>Pipe: events + pcm_frame (TCP IPC)
    Pipe->>Disk: events.jsonl / participants.json
    loop VAD / window segments
        Pipe->>Pipe: ASR CPU + polish
        Pipe->>Disk: transcript.jsonl / transcript.md
    end
    Note over Pipe,Bridge: control: chat_send / pause capture / rename / leave
    alt Конференция закрыта на стороне SaluteJazz
        SJ-->>Bridge: leave(callEnd) / destroy / disconnected
        Bridge->>Bridge: markRoomEnded → event room_ended + leave_requested
        Note over Bridge: dwell timer (JAZZ_BRIDGE_DWELL_MS) — только страховка
    else Оператор / control leave
        User->>Bridge: Ctrl+C / leave_room (SDK leave localEnd не стопает сессию)
    end
    Bridge->>Pipe: meeting_ended + shutdown
    Pipe->>Pipe: LLM protocol (optional)
    Pipe->>Disk: protocol.md (+ meta)
```

**Факт (v0.1.26+):** раньше сессия после ухода всех держалась на dwell до Ctrl+C / таймера. Сейчас `join_host.mjs` подписан на SDK `leave`(`callEnd`), `destroy`, `disconnected` → `room_ended` в store и ранний выход dwell через `leave_requested`; таймер — fallback (`sdk_session.mjs` `Promise.race` + `page.waitForTimeout(dwellMs)`).

## Artifacts per meeting

Типовая папка `meetings/<meeting-id>/`:

| Файл | Содержание |
|------|------------|
| `participants.json` | Состав, вход/выход |
| `events.jsonl` | Журнал событий (roster, chat, scribe, bridge_status, `room_ended`, …) |
| `transcript.md` | Хронологическая лента |
| `transcript.jsonl` | Сегменты; `text` после polish, `raw_text` при отличии |
| `chat.jsonl` / `chat.md` | Лента чата (если доступен chatPlugin) |
| `protocol.json` / `protocol.md` | MeetingProtocol + рендер |
| `run_meta.json` | Версия, ASR engine/model, RTF / lag / overflow / asr_errors, … |

Live resilience (v0.1.21+ night QA):

- Async ASR backlog: soft-cap `max_queued_audio_seconds` (default 300); overflow → drop-oldest + `asr_queue_overflow` / `lost_audio_seconds`.
- ASR exceptions mid-meeting → `asr_error`, воркер жив; транскрипт уже сброшенных сегментов сохраняется.
- Bridge TCP reconnect: `connectTcpWithRetry` + `bridge_reconnected`; RU-подсказка при отказе.
- Overload: `live_alerts` → optional `asr_mode=deferred` (PCM в `deferred_pcm/`, catch-up на `finish`); ASR segment watchdog `JAZZ_ASR_TIMEOUT_SECONDS`.
- Диск: preflight free-space; ротация `logs/bridge-*.log` (~5 МиБ × 3).
- GigaAM: utterance >25 s → portable chunk stitch (20 s), без pyannote.
- Эмуляторы без SaluteJazz: `stress-sim`, `long-meeting-sim` (ускоренные 2–3 ч, VmRSS plateau), `contention-sim` (4 трека + CPU busy threads; RU+EN router), `resilience-load` (30+ / silence / noise / flap).

CLI: `python -m jazz_scribe protocol --meeting-id <id>` (default extractive `none`); local LLM: `--provider openai_compatible`.

Также: `meetings/LATEST`, `logs/bridge-<session>.log` (ротация), selftest reports под `evals/reports/` / out-dir.

## Privacy notes

- Пароль комнаты и ключи — только локальный config/env; не в транскрипт/issues.
- Внешний LLM / Jev — только явный opt-in.
- См. [`docs/privacy.md`](../privacy.md).
