# CLI-справочник jazz-scribe

Сверка с `python -m jazz_scribe --help` и подкомандами (пакет **0.1.33**).  
Launcher Windows: `jazz-scribe.cmd <args>` (эквивалент модуля).  
Автотест дрейфа: `tests/test_docs_cli_drift.py`.  
Обновление portable: `scripts/update-jazz-scribe.ps1` / `scripts/update-jazz-scribe.cmd` (см. раздел ниже).

Глобально: `-h/--help`, `--version`, `--debug` (traceback при неожиданных ошибках; по умолчанию скрыт),
`--lang ru|en|auto` (язык справки и `--explain`; default `ru`; на логи/`errors_ru` не влияет),
`--explain` (пояснение инструмента / команды / опций без побочных эффектов).

Полные таблицы **всех** опций (RU/EN), единый источник `docs/cli-options.yaml`:

- [`docs/cli-options-ru.md`](cli-options-ru.md)
- [`docs/cli-options-en.md`](cli-options-en.md)

## Коды выхода

| Код | Значение |
|-----|----------|
| `0` | Успех |
| `1` | Логический fail (selftest/hillclimb/self-check/doctor/preflight FAIL) или неожиданная ошибка |
| `2` | Ошибка использования / отказ / нет секретов / неверная подкоманда |

Сообщения об ошибках — **на русском**, с кодом `[code]` и строкой `→` подсказкой действия; пишутся в **stderr**. Traceback только с `--debug`.

## Команды

| Команда | Назначение |
|---------|------------|
| `self-check` | Дымовая проверка portable install |
| `doctor` | Полная диагностика (версия, extras, диск, ffmpeg, секреты; `--json`) |
| `preflight` | Перед live: Node/bridge, диск→часы WAV, RAM, модели, TLS, env, ASR RTF |
| `completion` | Скрипт автодополнения `bash` / `zsh` |
| `fetch-models` | Скачать профиль моделей в `models/` |
| `simulate` | Встроенный room simulator → `meetings/` |
| `replay` | Проиграть IPC jsonl fixture |
| `protocol` | Собрать `protocol.md` из папки встречи |
| `serve-ingest` | TCP ingest для bridge (default `127.0.0.1:8765`) |
| `load-sim` | N-speaker load + RTF proxy |
| `stress-sim` / `long-meeting-sim` / `contention-sim` / `resilience-load` | Нагрузочные эмуляторы |
| `chaos-soak` | Seeded chaos на ускоренной mock-встрече (инварианты) |
| `meetings list\|purge` | Список / очистка `meetings/` |
| `selftest` | Offline scorer или live dual-join |
| `evals` | `loop` / `status` / `fetch-corpus` / `hillclimb` |
| `glossary suggest` | Локальные кандидаты в глоссарий |
| `glossary explain` | Какие glossary/number rules сработали на тексте |
| `selftest-dual-join` | createRoom speaker+scribe (нужен `JAZZ_SDK_KEY`) |
| `live` | Ingest + bridge одной командой (вход в комнату; алиаса `join` нет) |

Опечатка в имени команды → stderr с подсказкой «возможно, вы имели в виду…» и код `2`.

## Общие флаги ASR

Доступны у `simulate`, `replay`, `serve-ingest`, `load-sim`, `selftest`, `evals loop`, `live`, `preflight`, `resilience-load` (где применимо):

| Флаг | Значения / default |
|------|-------------------|
| `--asr` | `mock` \| `gigaam` \| `faster_whisper` \| `auto` \| `language_router` \| `mixed` \| `none` (**CLI default: mock**; у `live` — **auto**; `none` = только WAV) |
| `--asr-profile` | `fast` \| `balanced` \| `quality` (default `balanced`) |
| `--asr-model` | явный id; отключает RAM auto-fallback |
| `--asr-low-memory` | Whisper turbo→medium, medium→small |
| `--vad` | `energy` \| `silero` |
| `--asr-language` | default `ru` |
| `--asr-glossary` | repeatable → Whisper `initial_prompt` |
| `--asr-initial-prompt` | свой prompt |
| `--no-asr-polish` | выключить numbers/glossary polish |
| `--asr-glossary-file` / `--glossary-file` | TOML/JSON / rich pack / `manifest.toml` / каталог `config/glossaries/` |
| `--participants` / `--participants-file` | динамический glossary имён |
| `--asr-glossary-fuzzy` | opt-in fuzzy/Levenshtein для pack-записей с `fuzzy=true` (default off) |

## `live`

```text
jazz-scribe live [--app-home] [--meeting-id] [--host] [--port]
  [--window-seconds] [--mock] [--room-url URL] [--no-ask-url] [--headed]
  [--protocol-provider {none,openai_compatible,gigachat}]
  + ASR flags (product default --asr auto)
```

Читает `.env`; на TTY (без `--mock` / `--no-ask-url` / `--room-url`) спрашивает URL конференции
(Enter = адрес из конфига; `?psw=` в выводе как `***`). `--room-url` перекрывает `.env` только
на этот процесс и никуда не сохраняется. Ctrl+C → finish + optional protocol.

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
  [--mp3-dir DIR] [--out-dir] [--hyp-jsonl] [--perfect-hyp] [--baseline]
  [--tts {silence,fixture,espeak-ng,espeak,piper}] [--require-audio]
  [--app-home] [--timeout] [--room-url URL] [--no-ask-url] + ASR flags
```

- Offline CI smoke: `--mode offline --perfect-hyp --corpus smoke_ru` (URL не спрашивается)
- Live: нужен `JAZZ_SDK_KEY`; TTS default для live — `fixture`; ASR default для live — `auto` (mock на CLI remapped → auto); запрос/`--room-url` как у `live`
- Свои записи: `--mp3-dir` или `JAZZ_SELFTEST_MP3_DIR` (приоритет: флаг > env > корпус). Offline: `--asr` не mock; non-WAV декодируется через PyAV (portable) или ffmpeg. Отчёт без выдуманных WER/CER; sidecar `.txt` опционален; ошибка декода пишется в строку файла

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

## `llm` (portable Ollama)

Бинарник Ollama **не** в full-zip. Пин: `packaging/ollama.manifest.json` (пока placeholder sha — install откажет, пока владелец не заполнит).

```text
jazz-scribe llm ollama-install [--app-home] [--manifest]
jazz-scribe llm ollama-serve [--app-home] [--wait-seconds]
jazz-scribe llm ollama-stop [--app-home]
jazz-scribe llm ollama-status [--app-home]
jazz-scribe llm pull [--model] [--app-home] [--base-url]
```

См. [`runbook/llm-local.md`](runbook/llm-local.md).

`doctor` включает проверки self-check плюс: extras GigaAM/Whisper, модели на диске, свободное место, ffmpeg, сеть (опц.), права, наличие секретов **без печати значений**. Код `0` = нет FAIL; `1` = есть FAIL.

На portable launcher также встречаются формы `jazz-scribe.cmd --self-check` / `--doctor` / `--preflight` / `--fetch-models` (обёртка).

## `preflight`

Проверка **перед** live-встречей. Секреты только present/missing. Код `0` = нет `fail`; иначе ≠0.

```text
jazz-scribe preflight [--app-home] [--url URL] [--json] [--no-network]
  [--no-asr-probe] [--hours HOURS] + ASR flags
```

| Флаг | Смысл |
|------|--------|
| `--url` | URL комнаты/сервера — только DNS/TLS (без секретов); default host `salutejazz.ru` |
| `--json` | JSON-отчёт на stdout |
| `--no-network` | не проверять DNS/TLS |
| `--no-asr-probe` | не гонять 3 с синтетики через ASR |
| `--hours` | целевые часы mono WAV для оценки диска (default `3`) |

Типичные check id: `version`, `node`, `bridge_package` / `bridge_deps` / `bridge_bundle`, `disk` (`hours_wav≈…`), `meetings_perms`, `ram`, `models`, `env_sdk` / `env_room` / `env_password`, `salutejazz_dns` / `salutejazz_tls`, `power` (Windows StandbyIdle), `asr_probe` (WARN при RTF > 0.7).  
`live` сам печатает облегчённый preflight; `JAZZ_SKIP_PREFLIGHT=1` отключает. Симптомы: [`runbook/troubleshooting-ru.md`](runbook/troubleshooting-ru.md).

## `chaos-soak`

Только **mock** ASR. Одна ускоренная встреча с инъекцией сбоев по seed. Runbook: [`runbook/chaos-soak-ru.md`](runbook/chaos-soak-ru.md).

```text
jazz-scribe chaos-soak [--meetings-root] [--meeting-id]
  [--seed SEED] [--hours HOURS] [--speakers N]
  [--audio-budget-minutes M] [--window-seconds]
  [--max-queued-audio-seconds] [--ci-short]
  [--matrix] [--seeds 1,2,3,…]
```

| Флаг | Default / смысл |
|------|-----------------|
| `--seed` | RNG seed (воспроизводимость) |
| `--hours` | симулируемые wall-часы (PCM sparse) |
| `--audio-budget-minutes` | реальные минуты PCM (default ≈0.5×hours; мало при `--ci-short`) |
| `--ci-short` | крошечный бюджет для nightly |
| `--matrix` | прогон `DEFAULT_SEEDS` (10) или `--seeds` + aggregate |
| `--seeds` | CSV сидов (default `1,2,3,5,8,13,21,34,55,89`) |

Nightly: `--matrix --seeds 1,8,21 --ci-short`. Артефакты: `meetings/chaos-soak-s<N>/`.

## `resilience-load`

```text
jazz-scribe resilience-load [--meetings-root] [--meeting-id]
  [--speakers] [--window-seconds] [--max-queued-audio-seconds]
  [--silence-minutes] [--sync-asr] + ASR flags
```

30+ спикеров, churn, silence→speech, noise, reconnect flap — **без** SaluteJazz. `--silence-minutes 30` для маркера длинного idle; `--sync-asr` отключает async backlog.

## `glossary suggest` / `glossary explain`

```text
jazz-scribe glossary suggest PATHS…
  [--asr-glossary-file] [--min-count] [--max-candidates]
  [--format {text,json}] [--out FILE]

jazz-scribe glossary explain TEXT…
  [--asr-glossary-file] [--glossary-file]
  [--asr-glossary-fuzzy] [--format {text,json}]
```

Только локальные файлы / текст; **без сети**. Packs — opt-in (`config/glossaries/`); product default не расширяем. Дизайн: [`design/jargon-sets-ru.md`](design/jargon-sets-ru.md).

## Примеры

```bat
jazz-scribe.cmd doctor --json --no-network
jazz-scribe.cmd preflight --url https://salutejazz.ru --asr auto
jazz-scribe.cmd preflight --asr mock --no-network --json
jazz-scribe.cmd completion bash
jazz-scribe.cmd live
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
jazz-scribe.cmd evals loop --smoke
jazz-scribe.cmd evals loop --analyze --jev
jazz-scribe.cmd evals fetch-corpus sova
jazz-scribe.cmd load-sim --speakers 4 --rounds 5
jazz-scribe.cmd resilience-load --speakers 32 --silence-minutes 5
jazz-scribe.cmd chaos-soak --seed 1 --hours 3
jazz-scribe.cmd chaos-soak --matrix --seeds 1,8,21 --ci-short --hours 0.05
jazz-scribe.cmd glossary suggest meetings\last --format json --out candidates.json
jazz-scribe.cmd glossary explain "задеплоим в кубер" --asr-glossary-file config\glossaries\manifest.toml
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
jazz-scribe.cmd meetings purge --meeting-id old-room --dry-run
```

При расхождении с этим файлом приоритет у фактического `--help`.

## `scripts/update-jazz-scribe.ps1` (каналы full / logic)

Обёртка: `scripts/update-jazz-scribe.cmd`. Параметры и коды выхода — из самого скрипта (`.NOTES` / `param()` / `Exit-WithCode`), не из догадок.

### `-Mode auto|full|logic|logic-chain` (default `auto`)

| Mode | Поведение (по коду `Resolve-UpdateChannel` + apply) |
|------|-----------------------------------------------------|
| `auto` | Если в релизе есть `*-win-x64-logic.zip`, есть portable-установка и известна версия → кандидат logic; при несовместимости fingerprint/schema/`base_version` или сбое подготовки logic — **переход на full** с предупреждением. Нет logic-актива / нет VERSION / нет установки → сразу full. Цепочку сам не включает. |
| `full` | Только полный `*-win-x64.zip`. |
| `logic` | Только logic-zip. Нет актива / нет установки / несовместимость → **ошибка**, без silent fallback на full. С `-AllowChain` — см. ниже. |
| `logic-chain` | То же, что `-Mode logic -AllowChain`. |

Принудительно выбрать канал: `-Mode full` или `-Mode logic`. Пример: `scripts\update-jazz-scribe.cmd -Mode full -Version 0.1.33`.

### `-AllowChain` (цепочка logic)

Разрешает план из нескольких logic-пакетов, если `installed < base_version` цели. Лимит **`MaxLogicChainSteps = 3`**. План по метаданным **до** скачивания zip (GitHub Releases API или манифесты из `-LogicZip`). При сбое — откат к состоянию до цепочки. Длиннее лимита / нет промежуточных — EXIT **5** и предложение `-Mode full` без загрузки.

```bat
scripts\update-jazz-scribe.cmd -Mode logic -AllowChain -Version 0.1.33
scripts\update-jazz-scribe.cmd -Mode logic-chain -Version 0.1.33
```

### `-LogicZip` (офлайн / QA)

Локальный путь к `*-win-x64-logic.zip`. **Только** вместе с `-Mode logic` / `logic-chain`. Пропускает GitHub API и скачивание; проверка манифеста / fingerprint / атомарный apply — как обычно. Несколько путей (`;` / массив) или каталог с `*-win-x64-logic.zip` — для офлайн-цепочки с `-AllowChain`. Иначе exit **1**.

```bat
scripts\update-jazz-scribe.cmd -Mode logic -LogicZip C:\path\jazz-scribe-0.1.33-win-x64-logic.zip
scripts\update-jazz-scribe.cmd -Mode logic-chain -LogicZip C:\zips\a-logic.zip;C:\zips\b-logic.zip
```

### Коды выхода (из `.NOTES` скрипта)

| Код | Значение |
|-----|----------|
| `0` | Успех (обновлено или уже актуальная версия) |
| `1` | Ошибка аргументов / общая |
| `2` | Сеть / GitHub API |
| `3` | Несовпадение размера или SHA256 |
| `4` | Ошибка распаковки / установки / отката |
| `5` | Несовместимый logic (fingerprint / schema / `base_version` / цепочка) при **`-Mode logic`** |

При `-Mode auto` несовпадение отпечатка **не** даёт код 5 — updater уходит на full. Код **5** при отпечатке: сообщение вида `runtime_fingerprint не совпал … Нужен full-обновление (-Mode full)`.

Подробнее для операторов: [`runbook/release-channels-ru.md`](runbook/release-channels-ru.md), [`runbook/update-windows-ru.md`](runbook/update-windows-ru.md).
