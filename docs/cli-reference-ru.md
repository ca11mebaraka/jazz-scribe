# CLI-справочник jazz-scribe

Сверка с `python -m jazz_scribe --help` и подкомандами (пакет **0.1.21**).  
Launcher Windows: `jazz-scribe.cmd <args>` (эквивалент модуля).

Глобально: `-h/--help`, `--version`, `--debug` (traceback при неожиданных ошибках; по умолчанию скрыт).

## Коды выхода

| Код | Значение |
|-----|----------|
| `0` | Успех |
| `1` | Логический fail (selftest/hillclimb/self-check) или неожиданная ошибка |
| `2` | Ошибка использования / отказ / нет секретов / неверная подкоманда |

Сообщения об ошибках — **на русском**, с кодом `[code]` и строкой `→` подсказкой действия; пишутся в **stderr**. Traceback только с `--debug`.

## Команды

| Команда | Назначение |
|---------|------------|
| `self-check` | Дымовая проверка portable install |
| `doctor` | Полная диагностика (версия, extras, диск, ffmpeg, секреты; `--json`) |
| `preflight` | Перед live: Node/bridge, диск→часы WAV, RAM, модели, TLS, env, ASR RTF (`--url`, `--json`) |
| `completion` | Скрипт автодополнения `bash` / `zsh` |
| `fetch-models` | Скачать профиль моделей в `models/` |
| `simulate` | Встроенный room simulator → `meetings/` |
| `replay` | Проиграть IPC jsonl fixture |
| `protocol` | Собрать `protocol.md` из папки встречи |
| `serve-ingest` | TCP ingest для bridge (default `127.0.0.1:8765`) |
| `load-sim` | N-speaker load + RTF proxy |
| `stress-sim` / `long-meeting-sim` / `contention-sim` / `resilience-load` | Нагрузочные эмуляторы |
| `meetings list\|purge` | Список / очистка `meetings/` |
| `selftest` | Offline scorer или live dual-join |
| `evals` | `loop` / `status` / `fetch-corpus` / `hillclimb` |
| `glossary suggest` | Локальные кандидаты в глоссарий |
| `selftest-dual-join` | createRoom speaker+scribe (нужен `JAZZ_SDK_KEY`) |
| `live` | Ingest + bridge одной командой |

Опечатка в имени команды → stderr с подсказкой «возможно, вы имели в виду…» и код `2`.

## Общие флаги ASR

Доступны у `simulate`, `replay`, `serve-ingest`, `load-sim`, `selftest`, `evals loop`, `live`, `preflight` (где применимо):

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
| `--asr-glossary-file` | TOML/JSON / rich pack / `manifest.toml` / каталог `config/glossaries/` |
| `--asr-glossary-fuzzy` | opt-in fuzzy/Levenshtein для pack-записей с `fuzzy=true` (default off) |

## `live`

```text
jazz-scribe live [--app-home] [--meeting-id] [--host] [--port]
  [--window-seconds] [--mock] [--headed]
  [--protocol-provider {none,openai_compatible,gigachat}]
  + ASR flags (product default --asr auto)
```

Читает `.env`; Ctrl+C → finish + optional protocol.

## `simulate` / `replay` / `load-sim`

```text
jazz-scribe simulate [--meetings-root] [--meeting-id] [--window-seconds]
  [--protocol {none,openai_compatible,skip}] + ASR flags

jazz-scribe replay FIXTURE [--meetings-root] [--meeting-id] [--window-seconds]
  + ASR flags

jazz-scribe load-sim [--meetings-root] [--meeting-id]
  [--speakers] [--rounds] [--window-seconds] [--chunk-seconds] + ASR flags
```

## `selftest`

```text
jazz-scribe selftest --mode {offline,live} [--corpus] [--fixtures-dir]
  [--out-dir] [--hyp-jsonl] [--perfect-hyp] [--baseline]
  [--tts {silence,fixture,espeak-ng,espeak,piper}] [--require-audio]
  [--app-home] [--timeout] + ASR flags
```

- Offline CI smoke: `--mode offline --perfect-hyp --corpus smoke_ru`
- Live: нужен `JAZZ_SDK_KEY`; TTS default для live — `fixture`; ASR default для live — `auto` (mock на CLI remapped → auto)

## `selftest-dual-join`

```text
jazz-scribe selftest-dual-join [--app-home] [--out-dir] [--timeout]
```

Timeout также из `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S`.

## `evals`

| Подкоманда | Суть |
|------------|------|
| `loop` | Корпуса ≤ tier; `--smoke`, `--no-perfect-hyp`, `--analyze`, `--jev`, `--include-live`, `--no-update-state`, `--baseline`, … |
| `status` | Состояние `evals/state.json` |
| `fetch-corpus` | `sova` \| `sova_rudevices`; `--force`, `--seed`, `--n`, `--write-repo-artifacts`, `--app-home` |
| `hillclimb` | `--lever {glossary_hotwords,yo_to_ye}`; `--min-improvement` (default `0.01`); `--max-tier` |

## `protocol`

```text
jazz-scribe protocol meetings/<id>
jazz-scribe protocol --meeting-id ID [--meetings-root]
  [--provider {none,openai_compatible,gigachat}]
  [--allow-cloud] [--base-url] [--model] [--prompts-dir]
```

Путь к папке встречи **или** `--meeting-id` (нужен один из вариантов).  
`simulate --protocol none` уже пишет extractive протокол; `protocol` пересобирает его. `simulate --protocol skip` — без файла протокола.

## `meetings`

- `meetings list [--meetings-root]`
- `meetings purge [--older-than-days] [--meeting-id …] [--dry-run] [--yes]`  
  Destructive purge требует `--yes` (или только `--dry-run`).

## `serve-ingest`

```text
jazz-scribe serve-ingest [--host] [--port] [--meetings-root] [--meeting-id]
  [--window-seconds] + ASR flags
```

## `fetch-models` / `self-check` / `doctor` / `completion`

```text
jazz-scribe fetch-models [--profile {smoke,fast,balanced,quality}]
  [--models-dir] [--manifest] [--app-home]
jazz-scribe self-check [--app-home]
jazz-scribe doctor [--app-home] [--json] [--no-network] [--min-free-mb 512]
jazz-scribe completion {bash,zsh}
```

`doctor` включает проверки self-check плюс: extras GigaAM/Whisper, модели на диске, свободное место, ffmpeg, сеть (опц.), права, наличие секретов **без печати значений**. Код `0` = нет FAIL; `1` = есть FAIL.

На portable launcher также встречаются формы `jazz-scribe.cmd --self-check` / `--doctor` / `--fetch-models` (обёртка).

## Примеры

```bat
jazz-scribe.cmd doctor --json --no-network
jazz-scribe.cmd completion bash
jazz-scribe.cmd live
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
jazz-scribe.cmd evals loop --smoke
jazz-scribe.cmd evals loop --analyze --jev
jazz-scribe.cmd evals fetch-corpus sova
jazz-scribe.cmd load-sim --speakers 4 --rounds 5
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
jazz-scribe.cmd meetings purge --meeting-id old-room --dry-run
```

При расхождении с этим файлом приоритет у фактического `--help`.
