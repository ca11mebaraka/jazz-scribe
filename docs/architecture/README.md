# Архитектура jazz-scribe (v0.1.21+)

**Статус:** поставлено (shipped) на `main` (пакет **v0.1.21**, night-QA доработки поверх).  
Это снимок фактической реализации, а не «proposed до ADR». Детали решений — в [`docs/adr/`](../adr/README.md). Гипотезы и планы помечены явно.

## Оглавление диаграмм

| Тема | Раздел |
|------|--------|
| Компоненты (C4-уровень) | [§ Компоненты](#компоненты) |
| Live-встреча | [§ Поток live-встречи](#поток-live-встречи) |
| Постобработка ASR | [§ Пайплайн постобработки](#пайплайн-постобработки) |
| Eval loop | [§ Eval loop / hillclimb / SOVA](#eval-loop--hillclimb--sova) |
| Релиз | [§ Релизный процесс](#релизный-процесс) |
| C4-разрезы | [`context.md`](context.md) · [`containers.md`](containers.md) · [`components.md`](components.md) · [`data-flows.md`](data-flows.md) · [`ipc.md`](ipc.md) |

---

## Кратко

Портативное приложение под Windows 10/11 **без админ-прав**:

1. **Node bridge + Chromium** — Playwright запускает локальную страницу с бандлом `join_host`; SaluteJazz Web SDK (`@salutejs/jazz-sdk-web`) входит в комнату, шлёт per-participant PCM 16 kHz и события по **TCP newline-JSON** (IPC v1.1 duplex).
2. **Python CLI / pipeline** (`jazz-scribe`) — ingest, VAD/сегментация, ASR на CPU, полировка текста, локальный store `meetings/`, опциональный LLM-протокол, selftest/evals.
3. **ASR** — движки `gigaam` и `faster_whisper`; продукт `live`/`auto`: для `ru` сначала GigaAM (`v2_rnnt` / `v2_ctc` по профилю), иначе Whisper; VAD по умолчанию `energy` (Silero — opt-in).
4. **Диаризация акустическая отсутствует** — атрибуция спикера из per-participant MediaStream + roster.
5. **Упаковка** — `scripts/package-windows.ps1` (`-PackageKind both`) → full `jazz-scribe-<ver>-win-x64.zip` и (при непустом delta) logic `*-win-x64-logic.zip`; обновление — `scripts/update-jazz-scribe.cmd` (`-Mode auto|full|logic`, отпечаток `path-size-v1`; [ADR-0016](../adr/0016-release-channels-full-logic.md)).

---

## Компоненты

```mermaid
flowchart TB
  subgraph UserHost["Windows portable folder / app home"]
    CMD["jazz-scribe.cmd / CLI"]
    ENV[".env + env secrets"]
    subgraph Bridge["Node bridge ≥20"]
      IDX["src/index.mjs"]
      SDK["sdk_session.mjs + Playwright Chromium"]
      JH["browser/join_host.bundle.js<br/>SaluteJazz Web SDK"]
      IPCB["ipc.mjs / control_channel.mjs"]
    end
    subgraph Py["Python ≥3.11 pipeline"]
      LIVE["live.py / serve-ingest"]
      ING["ingest_server.py TCP :8765"]
      PIPE["pipeline.py"]
      ASR["asr/* factory · GigaAM · Whisper · polish"]
      VAD["vad.py + segmenter.py"]
      LLM["llm/* ProtocolBuilder"]
      JEV["jev/* protocol judge opt-in"]
      ST["selftest/* · evals_*"]
      STORE["meeting_store.py"]
    end
    MEET["meetings/&lt;id&gt;/"]
    MOD["models/ + corpora/"]
    LOGS["logs/"]
  end
  SJ["SaluteJazz cloud"]
  HF["Hugging Face / GigaAM weights"]
  LLME["Local Ollama / LM Studio<br/>или облако при allow_cloud"]
  SEL["Selectel AIG /decisions<br/>Jev TypeSafe"]

  CMD --> LIVE
  CMD --> ST
  ENV --> LIVE
  ENV --> SDK
  LIVE --> ING
  LIVE --> IDX
  IDX --> SDK --> JH --> SJ
  JH --> IPCB --> ING
  ING --> PIPE
  PIPE --> VAD --> ASR --> STORE
  PIPE --> STORE --> MEET
  PIPE -.->|control duplex| IPCB
  ASR --> MOD
  ASR --> HF
  PIPE --> LLM --> LLME
  ST --> ASR
  ST --> SEL
  JEV --> SEL
  LIVE --> LOGS
```

### Node bridge / join-host

| Часть | Путь | Факт |
|-------|------|------|
| Entry | `bridge/src/index.mjs` | TCP к ingest (`127.0.0.1:8765`), mock или SDK-сессия |
| Chromium | `bridge/src/browser_launch.mjs`, `sdk_session.mjs` | Playwright; локальный HTTP + `join_host.bundle.js` |
| SDK join | `bridge/browser/join_host.mjs` | `createJazzWebSdk` + `chatPlugin`; PCM через AudioContext 16 kHz |
| IPC | `bridge/src/ipc.mjs`, `control_channel.mjs` | `event` / `pcm_frame` / `shutdown` / `control` |
| Dual-join | `bridge/scripts/run_selftest_dual_join.mjs` | Speaker + scribe в createRoom; DoD по roster |

Секреты комнаты: `JAZZ_SDK_KEY`, `JAZZ_ROOM_*` / `JAZZ_ROOM_URL`, `JAZZ_BOT_NAME`. Значения не логируются.

### Python CLI

Команды (сверка с `--help` / `TOP_LEVEL_COMMANDS`):  
`self-check`, `doctor`, `preflight`, `completion`, `fetch-models`, `simulate`, `replay`, `protocol`, `serve-ingest`, `load-sim`, `stress-sim`, `long-meeting-sim`, `contention-sim`, `resilience-load`, `chaos-soak`, `meetings`, `selftest`, `evals`, `selftest-dual-join`, `glossary`, `llm`, `live`.  

Launcher aliases: `jazz-scribe.cmd --self-check|--doctor|--preflight|--fetch-models` → те же subcommands.  
Справочник: [`docs/cli-reference-ru.md`](../cli-reference-ru.md). Автотест дрейфа: `tests/test_docs_cli_drift.py`.

### ASR-слой

| Движок | Пакет / ids | Когда |
|--------|-------------|-------|
| **GigaAM** | optional `[asr-gigaam]`; `v2_ctc` (fast), `v2_rnnt` (balanced/quality) | RU `auto` первым, если установлен |
| **faster-whisper** | `[asr-whisper]`; `small` / `medium` / `large-v3-turbo` | non-RU `auto` первым; fallback для RU |
| **mock** | встроенный | CI default `--asr mock` |

`auto` (`asr/factory.py`): **ru** → GigaAM → Whisper → mock; **иначе** → Whisper → GigaAM → mock. Явный `--asr gigaam|faster_whisper` при ImportError **не** молчит — падает.

Профили / RTF-цели: `fast` 0.35 · `balanced` 0.6 · `quality` 0.9 (`asr/profiles.py`). Lag ≥8 s → шаг к более быстрому профилю.

VAD: default `energy`; `silero` только при `JAZZ_SILERO=1|true|yes`.  
**Не путать** с Whisper internal `vad_filter=True`.

Атрибуция: `participant_id` на PCM-кадрах + roster (`roster.py`). Отдельного diarization-модуля **нет**. Кросс-спикерное акустическое эхо (копия из колонок на чужом треке) отбрасывается first-wins: точное равенство фраз ≥ 15 символов и длинные нечёткие копии (≥ 10 токенов, Jaccard ≥ 0.80, отношение длин ≥ 0.85) — в окне ~2 с по `captured_at`; короткая полоса 4–9 токенов — только при Jaccard ≥ 0.90, в том же окне или при перекрытии интервалов сегментов ≥ 0.5 с. Копии 4–9 токенов с лишним словом (Jaccard ~0.78–0.83) и хоровые согласия короче 15 символов не глушатся. Сравнение по canonical id после склейки reconnect. Повтор той же фразы вне окна не глушится. Длинный GigaAM: portable chunk stitch (default **20 s** окна, **0.5 s** overlap + pause-snap ±**1 s**, hard-clamp ≤**25 s** longform limit пакета `gigaam`, без pyannote; [ADR-0015](../adr/0015-gigaam-pause-snap-longform.md)).

### Post-processing (polish)

Порядок (`asr/polish.py`): glossary → numbers. Default ON; `--no-asr-polish`.  
`raw_text` в `transcript.jsonl` — до polish, если текст изменился.  
Словарь: defaults в коде + `--asr-glossary-file` / `config/asr_glossary.toml`.  
**ё→е** — **не** продуктовый polish; только нормализация scorer/hillclimb (`yo_to_ye`).

Whisper-only: `clean_asr_text` + turbo decode guards (silence hallucination).

### LLM-слой и протокол

Провайдеры (`LlmConfig`): `none` (extractive), `openai_compatible` / `ollama` (loopback без `allow_cloud`), `hybrid` (rules→LLM verify), `hybrid_v2` (rules decisions + LLM actions; builder/`eval_protocol_llm.py`; CLI `--provider` пока без `hybrid_v2`), `gigachat` (только с `allow_cloud`).  
**Дефолт продукта ([ADR 0012](../adr/0012-protocol-default-rules-vs-hybrid.md)):** без локального endpoint → `none`; при живом loopback LLM → рекомендовать `hybrid`. Честный выигрыш на sealed probe — ориентир **≥3B**; 1.5B ≈ rules на decisions.  
Иерархия chunk→merge (`llm/builder.py`); при сбое — extractive + warning.  
Jev (`jev/`): opt-in judge через Selectel `POST …/aig/v1/decisions` (`TYPESAFE_API_KEY`); additive gate в `evals loop --jev`, не chat-completions.

### Selftest / evals

| Режим | Команда | Суть |
|-------|---------|------|
| Offline | `selftest --mode offline` | Корпуса T0–T5, WER/CER, thresholds |
| Live | `selftest --mode live` | Dual-join + fixture/TTS WAV → ASR |
| Dual-join smoke | `selftest-dual-join` | Node createRoom roster DoD |
| Eval loop | `evals loop` | Promote/rollback до max_tier **4**; T5 SOVA вне promote |
| Hillclimb | `evals hillclimb` | Один рычаг: `glossary_hotwords` \| `yo_to_ye` |
| SOVA | `evals fetch-corpus sova` | HF `bond005/sova_rudevices`, n=160 stratified; nightly `continue-on-error` |

Golden: `smoke_ru` (T0), `meeting_ru` (T1). SOVA — **secondary gate** (см. [ADR-0009](../adr/0009-sova-secondary-gate.md)): не блокирует CI promote.

### Упаковка и данные

```
<app-home>/
  jazz-scribe.cmd · runtime/{python,node,browser}
  bridge/ · models/ · meetings/ · logs/ · corpora/
  .env · scripts/update-jazz-scribe.*
```

`JAZZ_SCRIBE_HOME` или `%LOCALAPPDATA%/jazz-scribe` / XDG. Updater сохраняет `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`. Веса моделей в slim zip **не** входят; первый RU `auto` качает GigaAM ≈449 МиБ.

### Ограничения / память / RTF

| Тема | Факт |
|------|------|
| Whisper RAM | small ~1.6 ГБ · medium ~4.6 ГБ · turbo ~5.2 ГБ (`asr/memory.py`) |
| Low memory | `--asr-low-memory` / probe → turbo→medium→small |
| GigaAM disk | ~450 МиБ на модель |
| Headless PCM | исторически `maxRms=0` — исправлено (#20); live ASR verified |
| Без админ-прав | нет служб / HKLM / Program Files |

---

## Поток live-встречи

```mermaid
sequenceDiagram
  actor User
  participant CLI as jazz-scribe live
  participant Ingest as ingest TCP :8765
  participant Bridge as Node bridge
  participant Chromium as Chromium + join_host
  participant SJ as SaluteJazz
  participant Pipe as MeetingPipeline
  participant Disk as meetings/id/

  User->>CLI: live (читает .env)
  CLI->>Ingest: serve_ingest + MeetingPipeline
  CLI->>Bridge: spawn node src/index.mjs
  Bridge->>Chromium: Playwright page + SDK key hooks
  Chromium->>SJ: createSdkToken / join (withAnonymousJoin)
  SJ-->>Chromium: roster + remote MediaStreamTracks
  loop PCM + events
    Chromium->>Bridge: jazzScribeSend pcm/event
    Bridge->>Ingest: newline JSON ipc v1
    Ingest->>Pipe: handle_line
    Pipe->>Disk: events / participants / transcript*
    Note over Pipe: control → bridge<br/>chat_send / set_pcm_capture / set_display_name / leave
  end
  alt Конференция закрыта (SDK)
    SJ-->>Chromium: leave(callEnd) / destroy / disconnected
    Chromium->>Bridge: event room_ended + leave_requested
    Note over Bridge: dwellMs только страховка (poll 200ms)
  else Оператор
    User->>CLI: Ctrl+C / control leave_room
    Note over Chromium: leave(localEnd) намеренно не стопает сессию
  end
  Bridge->>Ingest: meeting_ended + shutdown
  CLI->>Pipe: finish + optional protocol
  Pipe->>Disk: protocol.json/md · run_meta.json
```

Подробнее артефакты: [`data-flows.md`](data-flows.md). IPC: [`ipc.md`](ipc.md) (`room_ended`, page→session `leave_requested`).

---

## Пайплайн постобработки

```mermaid
flowchart LR
  PCM["PCM s16le 16kHz<br/>per participant_id"] --> SEG{"segment_mode"}
  SEG -->|live: vad| VADU["VadUtteranceSegmenter"]
  SEG -->|fixed| FIX["FixedWindowSegmenter"]
  VADU --> GATE["GatedAsrEngine<br/>energy/silero"]
  FIX --> GATE
  GATE -->|silence| EMPTY["text = ''"]
  GATE -->|speech| ENG{"engine"}
  ENG -->|gigaam| G["GigaAM transcribe<br/>chunk ≤20s"]
  ENG -->|faster_whisper| W["Whisper + vad_filter<br/>+ clean_asr_text"]
  ENG -->|mock| M["MockAsrEngine"]
  G --> RAW["raw_text"]
  W --> RAW
  M --> RAW
  RAW --> POL{"polish?"}
  POL -->|on| GL["glossary"] --> NUM["numbers"] --> TXT["text"]
  POL -->|--no-asr-polish| TXT
  TXT --> OUT["TranscriptSegment<br/>+ roster name"]
```

---

## Eval loop / hillclimb / SOVA

```mermaid
flowchart TB
  LOOP["evals loop<br/>corpora tier ≤ target"] --> SCORE["selftest scorer<br/>WER/CER/attribution"]
  SCORE --> ANALYZE{"--analyze?"}
  ANALYZE -->|yes| REG["baseline / history regression"]
  REG --> PROMOTE{"golden OK + streak?"}
  PROMOTE -->|promote_after_n| UP["target_tier++ ≤ 4"]
  PROMOTE -->|fail / regress| DOWN["rollback tier"]
  LOOP --> JEV{"--jev?"}
  JEV -->|TYPESAFE_API_KEY| JUDGE["jev protocol judge<br/>synthetic goldens"]
  JEV -->|нет ключа| SKIP["skipped pass"]
  SOVA["tier 5 SOVA RuDevices"] -.->|nightly continue-on-error<br/>вне promote max_tier=4| LOOP
  HC["evals hillclimb<br/>один рычаг"] --> DRAFT["PR body draft<br/>без auto-merge"]
```

Дизайн: [`docs/design/autonomous-eval-loop-ru.md`](../design/autonomous-eval-loop-ru.md), [`docs/design/jev-testing-ru.md`](../design/jev-testing-ru.md).

---

## Релизный процесс

```mermaid
flowchart LR
  DEV["Коммит на main<br/>см. ADR-0011"] --> CI["CI windows-latest<br/>ruff · pytest · selftest · evals smoke · bridge · package"]
  CI -->|green| TAG["git tag vX.Y.Z<br/>== HEAD origin/main"]
  TAG --> REL["release.yml<br/>PackageKind both · O4 gate · verify logic"]
  REL --> ZIP["GH Release<br/>full + optional logic zip<br/>ADR-0016"]
  ZIP --> UPD["update-jazz-scribe.cmd<br/>-Mode auto|full|logic"]
  NIGHT["evals-nightly.yml"] -.-> CI
  LIVEW["selftest-live.yml"] -.-> CI
```

Ограничение: release workflow **отклонит** тег, если он не на HEAD `main`.  
PR create у GitHub App может давать **403** — тогда прямой push в `main` после зелёного CI ([ADR-0011](../adr/0011-direct-push-main.md)).  
Каналы full/logic и `RUNTIME_FINGERPRINT`: [ADR-0016](../adr/0016-release-channels-full-logic.md), [`components.md`](components.md#packaging--release-channels-scripts), [`../runbook/release-channels-ru.md`](../runbook/release-channels-ru.md).

---

## Конфигурация и профили

Единый SSoT: `jazz_scribe.settings` (`resolve_str` / `resolve_bool`) — **CLI > env > toml > default**.  
TOML: `config/jazz-scribe.toml` или `JAZZ_SCRIBE_CONFIG` (битый TOML → default + warning, без краша). См. [`config/README.md`](../config/README.md).

| Область | Источник |
|---------|----------|
| Секреты | `.env` / env / `JAZZ_SDK_KEY_FILE` — см. [`config/README.md`](../config/README.md) |
| ASR CLI | `--asr`, `--asr-profile`, `--asr-model`, `--asr-low-memory`, `--vad`, `--no-asr-polish`, `--glossary-file` / `--asr-glossary-file`, … |
| Chat ACL | `JAZZ_SCRIBE_OPERATORS`, `JAZZ_SCRIBE_COMMAND_ALLOW` |
| Logging | `JAZZ_LOG_LEVEL` / `[logging].level` → `logging_setup.configure_logging` (+ rotation в `logs/`) |
| Disk / doctor | `disk_util` free-space; `doctor --min-free-mb`; RU `path_not_writable` / `disk_low` / `disk_full` |
| Alerts | `JAZZ_ALERT_*`, `JAZZ_AUTO_DEFER_ASR` → `live_alerts` |
| Watchdogs | `JAZZ_ASR_TIMEOUT_SECONDS` → `watchdog.run_with_timeout` |
| Evals | `config/evals.toml`, `evals/state.json` |
| Selftest thresholds | `config/selftest.toml` |
| Glossary | `config/asr_glossary.toml` + `glossary suggest\|explain` |
| Typing (soft) | mypy allowlist core (`scripts/run-mypy-core.*`); CI non-blocking |

---

## Что устарело в старых доках (исправлено этим снимком)

| Было | Факт |
|------|------|
| Architecture status `proposed`, «после spike M1» | Shipped v0.1.x |
| Связь bridge↔Python: «WebSocket или stdio» | TCP newline-JSON duplex (stdio framing совместим) |
| ADR-0002: FW turbo primary, GigaAM-v3 `e2e_rnnt`, Silero default, `auto` FW-first | RU GigaAM `v2_*` first; Whisper `balanced→medium`; VAD `energy` |
| «Диаризация» как отдельный ASR-шаг | Только per-track attribution |
| ё/yo как polish продукта | Только eval normalize |
| Запись «до Ctrl+C» / только dwell | SDK `callEnd`/`destroy`/`disconnected` → `room_ended` + early leave; dwell — страховка |
| Один zip в Release | full + optional logic (`*-win-x64-logic.zip`) |

---

## Связанные документы

- ASR migration assessment (#47, research): [`ASR_TARGET_ARCHITECTURE.md`](ASR_TARGET_ARCHITECTURE.md) · [`../design/ASR_MIGRATION_ASSESSMENT.md`](../design/ASR_MIGRATION_ASSESSMENT.md) · [ADR-0017](../adr/0017-asr-gigaam-v4-ort-silero-assessment.md)
- ADR: [`../adr/README.md`](../adr/README.md)
- Runbook / user guide: [`../runbook/`](../runbook/README.md)
- Troubleshooting: [`../runbook/troubleshooting-ru.md`](../runbook/troubleshooting-ru.md)
- CLI: [`../cli-reference-ru.md`](../cli-reference-ru.md)
- Privacy: [`../privacy.md`](../privacy.md)
- Verification evidence: [`../verification/`](../verification/)
