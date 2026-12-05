# Configuration reference (stub)

Полный справочник появится с конфигурационной моделью (M2+).

## Sources (planned)

| Источник | Назначение |
|----------|------------|
| `config/*.toml` | Несекретные настройки |
| Environment / `.env` | Секреты |
| Опциональный файл ключа вне repo | SDK key |
| CLI flags | Переопределение на запуск |

Секреты **никогда** не коммитятся. См. `.gitignore`, [`.env.example`](../../.env.example), [`docs/privacy.md`](../privacy.md).

## Secrets

| Variable / file | Required | Notes |
|-----------------|----------|-------|
| `JAZZ_SDK_KEY` | Yes for SDK join | Приватный ключ проекта SaluteJazz Studio |
| `JAZZ_SDK_KEY_FILE` | No | Абсолютный путь к файлу с ключом вне репозитория |
| `JAZZ_ROOM_ID` / `JAZZ_CONFERENCE_ID` | For live room | Идентификатор комнаты/конференции |
| `JAZZ_ROOM_PASSWORD` | If not only via CLI | Пароль комнаты; не логировать |
| `JAZZ_ROOM_URL` | Optional alternative | Invite URL; `?psw=` автоматически декодируется |
| `JAZZ_LLM_API_KEY` | If cloud LLM | OpenAI-compatible / GigaChat и т.п. |

Заказчик задаёт `JAZZ_SDK_KEY` в секретах Cursor самостоятельно. Агенты значение в чат не запрашивают. При утечке — ротация ([runbook](../runbook/README.md)).

## Planned setting groups

### Room / bot

- `room.url` / `room.conference_id`
- `room.password` (secret)
- `bot.display_name` (default явно помечает протоколиста)
- `bot.disclosure_message`

### Audio / ASR

- 16 kHz mono PCM; VAD; segment `N` seconds
- ASR engine + model under `models/`
- Profiles (Whisper fallback): `fast`=`small`, `balanced`=`medium`, `quality`=`large-v3-turbo`; RU `auto` prefers GigaAM `v2_rnnt` when installed (portable v0.1.21+); `--asr-low-memory` / RAM fallback
- Post-ASR polish (default): numbers/dates + term glossary; `--no-asr-polish`, `--asr-glossary-file` (`config/asr_glossary.toml`)
- Portable zip ships Whisper+GigaAM Python deps but excludes weights; first RU run downloads GigaAM ≈449 MiB

### LLM / protocol (M3)

- Provider: `openai_compatible` | `gigachat` | `none`
- **CLI/product default for offline CI:** `none` (extractive). Preferred interactive default when a local server exists: `openai_compatible` on loopback.
- `allow_cloud: false` by default; remote URLs / `gigachat` require `--allow-cloud` / `allow_cloud: true`
- `base_url`, `model`, `api_key_env` (name only), temperature, context limits
- Recommended compact local model: `qwen2.5:1.5b-instruct` (Ollama/llama.cpp OpenAI-compatible).
- Code default model id in config: `qwen2.5:1.5b-instruct-q4_K_M`.
- Prompts: packaged `jazz_scribe/prompts/ru/` (+ optional override dir)
- Hierarchical chunk→merge when transcript exceeds `context_limit_chars`
- Build time is written to protocol meta as `meta.elapsed_ms`.

See also: [`docs/runbook/llm-local.md`](../runbook/llm-local.md)

Практика для релиза `v0.1.0`:

- для локального запуска рекомендуйте localhost endpoint (Ollama / LM Studio / llama.cpp server);
- `gigachat` и прочие удалённые endpoint'ы включайте только при явном согласии на отправку транскрипта во внешний API;
- секреты провайдера держите только в локальном env/Cursor Secrets.

### Storage

- `meetings.root` (default `./meetings`)
- Retention: `jazz-scribe meetings purge --older-than-days N --yes`
- Optional env hint: `JAZZ_RETENTION_DAYS` (document for ops; no background Windows service)

### Bridge

- WebSocket/stdio; portable Chromium/Electron paths

### Chat / `/scribe` commands (#65 / #011)

**Portable (`.env`, рекомендуется):**

```env
JAZZ_SCRIBE_OPERATORS=Николай
# All participants (OFF by default); leave still needs confirm + disclosure warning:
# JAZZ_SCRIBE_OPERATORS=*
# JAZZ_SCRIBE_OPERATOR_IDS=
# JAZZ_SCRIBE_COMMAND_ALLOW=whitelist
```

`live` / `serve-ingest` читают эти переменные через `ChatCommandsConfig.resolve()`. Без `JAZZ_SCRIBE_OPERATORS` whitelist пуст → все команды отклоняются. `OPERATORS=*` / `COMMAND_ALLOW=any` → любой участник.

```toml
[chat]
enabled = true
store_private = false

[chat.commands]
prefix = "/scribe"
leave_confirm_ttl_seconds = 60
# allow: owner | whitelist | any  (default whitelist)
allow = "whitelist"
whitelist_names = ["Николай"]
whitelist_ids = []
# owner mode extras:
# owner_ids = []
# owner_names = []
```

| Режим `allow` | Кто может слать команды |
|---------------|-------------------------|
| `whitelist` (default) | `whitelist_ids` / нормализованные `whitelist_names` (+ env operators) |
| `owner` | `role=owner` или `owner_ids` / `owner_names` |
| `any` | любой участник (только тестовые комнаты) |

Команды: `pause` · `resume` · `status` · `leave` · `leave confirm` (TTL 60 с).  
Собственные ответы бота не парсятся. См. [`docs/design/chat-and-control-ru.md`](../design/chat-and-control-ru.md) §7.

## Example (illustrative, no secrets)

```toml
# config/example.toml
bot.display_name = "Протоколист (запись)"
asr.profile = "balanced"
llm.provider = "none"
meetings.root = "./meetings"
```

```env
# .env — local only
JAZZ_SDK_KEY=
# JAZZ_SDK_KEY_FILE=C:\Users\...\AppData\Local\jazz-scribe\secrets\jazz_sdk_key
JAZZ_ROOM_PASSWORD=
JAZZ_LLM_API_KEY=
```
