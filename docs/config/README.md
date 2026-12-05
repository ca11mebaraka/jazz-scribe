# Configuration reference

Актуально для **v0.1.21**. Секреты **никогда** не коммитятся. См. `.gitignore`, [`.env.example`](../../.env.example), [`docs/privacy.md`](../privacy.md).

## Sources

| Источник | Назначение |
|----------|------------|
| `config/*.toml` | Несекретные настройки (evals, selftest, glossary sample) |
| Environment / `.env` | Секреты и runtime overrides |
| `JAZZ_SDK_KEY_FILE` | SDK key вне repo |
| CLI flags | Переопределение на запуск ([`cli-reference-ru.md`](../cli-reference-ru.md)) |

## Secrets

| Variable / file | Required | Notes |
|-----------------|----------|-------|
| `JAZZ_SDK_KEY` | Yes for SDK join | SaluteJazz Studio |
| `JAZZ_SDK_KEY_FILE` | No | Абсолютный путь к файлу ключа |
| `JAZZ_ROOM_ID` / `JAZZ_CONFERENCE_ID` | For live room | |
| `JAZZ_ROOM_PASSWORD` | If needed | Не логировать |
| `JAZZ_ROOM_URL` | Optional | Invite URL; `?psw=` декодируется |
| `JAZZ_LLM_API_KEY` | If cloud/local auth LLM | Имя env задаётся в LLM config |
| `TYPESAFE_API_KEY` | If `evals loop --jev` | Selectel AIG / Jev |
| `HF_TOKEN` / `HF_API_KEY` | Optional | Whisper download |
| `JAZZ_SILERO` | Optional | `1/true/yes` → попытка Silero VAD |
| `JAZZ_AVAILABLE_RAM_MB` | Optional | Override RAM probe |
| `JAZZ_SCRIBE_HOME` | Optional | App home |
| `JAZZ_BOT_NAME` | Optional | Display name base |
| `JAZZ_SCRIBE_OPERATORS` | For `/scribe` ACL | Имена через запятую или `*` |

## ASR

- PCM 16 kHz mono; VAD default `energy`; segment vad/fixed.
- Engines: `mock` \| `gigaam` \| `faster_whisper` \| `auto` ([ADR-0007](../adr/0007-gigaam-ru-auto.md)).
- Profiles: GigaAM `fast→v2_ctc`, `balanced/quality→v2_rnnt`; Whisper `fast→small`, `balanced→medium`, `quality→large-v3-turbo`.
- `live` default engine: **`auto`**. CLI argparse default для других команд: **`mock`**.
- Polish default ON ([ADR-0008](../adr/0008-asr-polish-pipeline.md)): `--no-asr-polish`, `--asr-glossary-file`.
- Portable v0.1.21+: deps Whisper+GigaAM; weights not in zip; first RU download ≈449 MiB.

## LLM / protocol

- Provider: `none` \| `openai_compatible` \| `gigachat`
- Default offline: `none` (extractive). Loopback OpenAI-compatible без `allow_cloud`.
- Remote / `gigachat` требуют `allow_cloud`.
- Default model id в коде: `qwen2.5:1.5b-instruct-q4_K_M`; base `http://127.0.0.1:11434/v1`.
- Prompts: `jazz_scribe/prompts/ru/`; hierarchical chunk→merge.
- См. [`runbook/llm-local.md`](../runbook/llm-local.md), [ADR-0003](../adr/0003-llm-provider-layer.md).

## Storage

- `meetings/` (или `--meetings-root` / app home)
- `meetings purge --older-than-days N --yes`
- `models/`, `logs/`, `corpora/` (SOVA cache)

## Bridge / IPC

- Продуктовый канал: **TCP** newline-JSON duplex (default `127.0.0.1:8765`), [ADR-0006](../adr/0006-ipc-v1.1-control-channel.md).
- Chromium via Playwright under `runtime/browser`.

## Chat / `/scribe`

```env
JAZZ_SCRIBE_OPERATORS=Николай
# JAZZ_SCRIBE_OPERATORS=*
# JAZZ_SCRIBE_COMMAND_ALLOW=whitelist
```

Без operators whitelist пуст → команды отклоняются. Команды: `pause` · `resume` · `status` · `leave` · `leave confirm`.  
См. [`design/chat-and-control-ru.md`](../design/chat-and-control-ru.md).

## Evals / Jev / SOVA

- `config/evals.toml` — tiers 0–5, promote caps, `[jev]`
- `config/selftest.toml` — WER/CER thresholds
- SOVA: [ADR-0009](../adr/0009-sova-secondary-gate.md); Jev: [ADR-0010](../adr/0010-jev-protocol-judge.md)

## Example

```env
# .env — local only
JAZZ_SDK_KEY=
JAZZ_ROOM_URL=
JAZZ_SCRIBE_OPERATORS=Николай
# JAZZ_LLM_API_KEY=
# TYPESAFE_API_KEY=
```
