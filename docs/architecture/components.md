# C3 — Components

**Статус:** поставлено (v0.1.21). Обзорный граф: [`README.md`](README.md).

## Jazz Bridge

```mermaid
flowchart TB
  subgraph Bridge["Jazz Bridge (Node)"]
    IDX["index.mjs"]
    LAUNCH["browser_launch.mjs"]
    SESS["sdk_session.mjs"]
    JH["join_host.bundle.js"]
    IPC["ipc.mjs"]
    CTRL["control_channel.mjs"]
    TCP["tcp_client.mjs"]
  end
  SDK["@salutejs/jazz-sdk-web"]
  PY["Python ingest"]

  IDX --> TCP
  IDX --> SESS
  SESS --> LAUNCH
  SESS --> JH
  JH --> SDK
  SESS --> IPC
  CTRL --> SESS
  TCP <-->|newline JSON| PY
  IPC --> TCP
```

| Компонент | Роль |
|-----------|------|
| Session | Join/leave, dwell (fallback), room-end via SDK `callEnd`/`destroy`/`disconnected` → `leave_requested`, reconnect, display name rename |
| Roster/chat | participant_* events, chatPlugin → chat_message / scribe; `room_ended` в events.jsonl |
| Audio | Per remote track → PCM s16le 16 kHz base64 frames |
| Control | `chat_send`, `leave_room`, `set_pcm_capture`, `set_display_name`, `ack` |

## Packaging / release channels (scripts)

Не часть runtime-графа выше; артефакты релиза `release.yml` + `package-windows.ps1`.

| Модуль | Роль |
|--------|------|
| `scripts/runtime_fingerprint.py` (+ `.ps1`) | Отпечаток рантайма `path-size-v1`; файл `RUNTIME_FINGERPRINT` в full-zip |
| `scripts/build_logic_package.py` | Сборка `*-win-x64-logic.zip` + `logic-manifest.json` (delta или полный logic-tree) |
| `scripts/verify_logic_zip.py` | Проверка logic-zip (forbidden paths, size ≤32 MiB, манифест) |
| `scripts/gate_logic_fingerprint.py` | O4: сравнение fingerprint текущего full-zip с base full-zip |
| `scripts/package-windows.ps1` | `-PackageKind full\|logic\|both`, `-LogicBaseZip` / `-LogicBaseVersion` |
| `scripts/update-jazz-scribe.ps1` | `-Mode auto\|full\|logic`, `Invoke-LogicUpdate` / rollback |

## Python Pipeline

```mermaid
flowchart TB
  subgraph Py["Python Pipeline"]
    ING["ingest_server"]
    PIPE["pipeline"]
    VAD["vad + segmenter"]
    ASR["ASR factory + engines + polish"]
    ROSTER["roster"]
    CHAT["chat_store + scribe_commands"]
    TRANS["transcript writers"]
    PROTO["llm ProtocolBuilder"]
    STORE["meeting_store"]
    ST["selftest / evals / jev"]
  end
  ING --> PIPE
  PIPE --> ROSTER --> STORE
  PIPE --> CHAT --> STORE
  PIPE --> VAD --> ASR --> TRANS --> STORE
  PIPE --> PROTO --> STORE
  ST --> ASR
```

| Компонент | Роль |
|-----------|------|
| Ingest | ThreadedTCPServer duplex; fan-out `send_line` |
| VAD/Segmenter | energy/silero gate; vad utterances или fixed windows |
| ASR | auto/gigaam/faster_whisper/mock/language_router; polish; memory fallback; GigaAM longform stitch (20 s / 0.5 s ov / ±1 s pause-snap, clamp ≤25 s) |
| Transcript | `transcript.jsonl` (`text` + optional `raw_text`) / `.md` |
| Protocol | none/extractive или openai_compatible/gigachat |
| Meeting store | participants, events (`asr_error` / `asr_queue_overflow`), chat, protocol, run_meta |
| Selftest/evals | offline/live/dual-join, loop, hillclimb, Jev; corpora noise/interrupt/3–5 speakers |
| Resilience | `errors_ru`, disk/log rotation, `stress-sim` / `long-meeting-sim` / `contention-sim` / `resilience-load`, language router, RSS caps, mid-session reconnect, live alerts, ASR/LLM watchdogs, deferred ASR catch-up, mock-SFU races, glossary/participants live polish, Windows `--self-check` |
