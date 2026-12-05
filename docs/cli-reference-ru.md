# CLI-справочник jazz-scribe

Сверка с `python -m jazz_scribe --help` и подкомандами (пакет **0.1.21**).  
Launcher Windows: `jazz-scribe.cmd <args>` (эквивалент модуля).

Глобально: `-h/--help`, `--version`.

## Команды

| Команда | Назначение |
|---------|------------|
| `self-check` | Дымовая проверка portable install |
| `fetch-models` | Скачать профиль моделей в `models/` |
| `simulate` | Встроенный room simulator → `meetings/` |
| `replay` | Проиграть IPC jsonl fixture |
| `protocol` | Собрать `protocol.md` из папки встречи |
| `serve-ingest` | TCP ingest для bridge (default `127.0.0.1:8765`) |
| `load-sim` | N-speaker load + RTF proxy |
| `meetings list\|purge` | Список / очистка `meetings/` |
| `selftest` | Offline scorer или live dual-join |
| `evals` | `loop` / `status` / `fetch-corpus` / `hillclimb` |
| `selftest-dual-join` | createRoom speaker+scribe (нужен `JAZZ_SDK_KEY`) |
| `live` | Ingest + bridge одной командой |

## Общие флаги ASR

Доступны у `simulate`, `replay`, `serve-ingest`, `load-sim`, `selftest`, `evals loop`, `live` (где применимо):

| Флаг | Значения / default |
|------|-------------------|
| `--asr` | `mock` \| `gigaam` \| `faster_whisper` \| `auto` (**CLI default: mock**; у `live` в коде продукта — **auto**) |
| `--asr-profile` | `fast` \| `balanced` \| `quality` (default `balanced`) |
| `--asr-model` | явный id; отключает RAM auto-fallback |
| `--asr-low-memory` | Whisper turbo→medium, medium→small |
| `--vad` | `energy` \| `silero` |
| `--asr-language` | default `ru` |
| `--asr-glossary` | repeatable → Whisper `initial_prompt` |
| `--asr-initial-prompt` | свой prompt |
| `--no-asr-polish` | выключить numbers/glossary polish |
| `--asr-glossary-file` | TOML/JSON словарь терминов |

## `live`

```text
jazz-scribe live [--app-home] [--meeting-id] [--host] [--port]
  [--window-seconds] [--mock] [--headed]
  [--protocol-provider {none,openai_compatible,gigachat}]
  + ASR flags
```

Читает `.env`; Ctrl+C → finish + optional protocol.

## `selftest`

```text
jazz-scribe selftest --mode {offline,live} [--corpus] [--fixtures-dir]
  [--out-dir] [--hyp-jsonl] [--perfect-hyp] [--baseline]
  [--tts {silence,fixture,espeak-ng,espeak,piper}] [--require-audio]
  [--app-home] [--timeout] + ASR flags
```

- Offline CI smoke: `--mode offline --perfect-hyp --corpus smoke_ru`
- Live: нужен `JAZZ_SDK_KEY`; TTS default для live — `fixture`

## `selftest-dual-join`

```text
jazz-scribe selftest-dual-join [--app-home] [--out-dir] [--timeout]
```

Timeout также из `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S`.

## `evals`

| Подкоманда | Суть |
|------------|------|
| `loop` | Корпуса ≤ tier; `--smoke`, `--no-perfect-hyp`, `--analyze`, `--jev`, `--include-live`, … |
| `status` | Состояние `evals/state.json` |
| `fetch-corpus` | `sova` \| `sova_rudevices`; `--force`, `--seed`, `--n`, … |
| `hillclimb` | `--lever {glossary_hotwords,yo_to_ye}` |

## `protocol`

```text
jazz-scribe protocol --meeting-id ID [--provider {none,openai_compatible,gigachat}]
  [--allow-cloud] [--base-url] [--model] [--prompts-dir]
```

## `meetings`

- `meetings list [--meetings-root]`
- `meetings purge [--older-than-days] [--meeting-id …] [--yes]`

## `fetch-models` / `self-check`

```text
jazz-scribe fetch-models [--profile {fast,balanced,quality}] …
jazz-scribe self-check
```

На portable launcher также встречаются формы `jazz-scribe.cmd --self-check` / `--fetch-models` (обёртка).

## Примеры

```bat
jazz-scribe.cmd live
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
jazz-scribe.cmd evals loop --smoke
jazz-scribe.cmd evals loop --analyze --jev
jazz-scribe.cmd evals fetch-corpus sova
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
```

При расхождении с этим файлом приоритет у фактического `--help`.
