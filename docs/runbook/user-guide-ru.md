# Руководство пользователя jazz-scribe (Windows 10/11, без прав администратора)

## 1. Для чего нужен jazz-scribe

`jazz-scribe` подключается к встрече SaluteJazz как видимый участник, локально сохраняет расшифровку речи по участникам и формирует протокол встречи. Проект рассчитан на работу **без административных прав**: без установщика, без Windows Service и без записи в machine PATH.

## 2. Установка portable zip

1. Скачайте полный архив `jazz-scribe-0.1.38-win-x64.zip` (первая установка всегда с полного пакета).
2. Распакуйте архив в папку пользователя, например:

```text
%USERPROFILE%\Apps\jazz-scribe\
```

3. Не используйте:
   - `C:\Program Files\`
   - установщик с UAC
   - изменение системного PATH

После распаковки рядом с `jazz-scribe.cmd` должны быть каталоги `runtime\python`, `runtime\node`, `bridge`, `models`, `meetings`, `logs`.

### Обновление (full и logic)

Уже установленную сборку обновляйте так:

```bat
scripts\update-jazz-scribe.cmd
```

По умолчанию режим `-Mode auto`: если рантайм той же линейки, что в новом релизе, скачивается маленький **logic**-пакет (~0.4–3 MB) вместо полного zip (~380 MB). Если рантайм не совпал (другая линейка Python/Node и т.п.) — обновление само уйдёт на **полный** пакет; это нормально, не ошибка.

Посмотреть текущую версию и быстро проверить установку:

```bat
jazz-scribe.cmd --version
jazz-scribe.cmd --self-check
```

Режим канала задаётся явно, если нужно:

```bat
scripts\update-jazz-scribe.cmd -Mode full
scripts\update-jazz-scribe.cmd -Mode logic
```

Полный канал (`-Mode full` / auto→full) после копирования **чистит orphan-файлы** в `runtime\python` (и других managed-корнях) по эталону zip: обновление **поверх** старой папки не должно оставлять смесь site-packages (например numpy 2.x + метки 1.26). Данные `meetings/`, `models/`, `logs/`, `runtime\browser`, `runtime\ollama`, `.env` не трогает. Подробнее: [`update-windows-ru.md`](update-windows-ru.md).

Если при `-Mode logic` скрипт пишет, что **отпечаток не совпал** (код выхода **5**), рантайм установки и logic-пакет из разных линеек. Сделайте полное обновление:

```bat
scripts\update-jazz-scribe.cmd -Mode full
```

Подробности и параметры: [`update-windows-ru.md`](update-windows-ru.md), [`release-channels-ru.md`](release-channels-ru.md).

## 3. Первичная настройка

1. Скопируйте `.env.example` в `.env`.
2. Заполняйте секреты **только локально**:

| Переменная | Когда нужна | Комментарий |
|------------|-------------|-------------|
| `JAZZ_SDK_KEY` | всегда для live join | ключ проекта SaluteJazz Studio |
| `JAZZ_ROOM_ID` / `JAZZ_ROOM_PASSWORD` | для подключения к комнате | не публиковать в чате/issue |
| `JAZZ_ROOM_URL` | альтернатива `ROOM_ID` + `ROOM_PASSWORD` | invite URL; на `live` можно переопределить запросом/`--room-url` только на этот запуск |
| `JAZZ_LLM_API_KEY` | только для облачного LLM | например, GigaChat/OpenAI-compatible |

3. Если используете Cursor Cloud Agents, секреты добавляйте только через Cursor Secrets.

## 4. Самопроверка, doctor и preflight

Узкая дымовая проверка portable-раскладки:

```bat
jazz-scribe.cmd --self-check
REM то же: jazz-scribe.cmd self-check
```

Полная диагностика (рекомендуется новичкам и после обновления):

```bat
jazz-scribe.cmd doctor
jazz-scribe.cmd doctor --json --no-network
```

`doctor` включает self-check и дополнительно: extras Whisper/GigaAM, место на диске, ffmpeg, подсказку по микрофону, секреты только как **set/missing** (значения не печатаются). Код `0` = нет FAIL; `1` = есть FAIL.

**Перед реальной встречей** — `preflight` (часы WAV на диске, RAM под движок, модели, DNS/TLS SaluteJazz без секретов, env пароля, права meetings, сон Windows, probe ASR RTF):

```bat
jazz-scribe.cmd preflight --url https://salutejazz.ru
jazz-scribe.cmd preflight --asr auto --asr-profile balanced --json
jazz-scribe.cmd preflight --asr mock --no-network
```

`preflight` (как и `live`) читает `.env` рядом с `jazz-scribe.cmd` / `--app-home` — значения секретов **не печатаются**, только set/missing.  
Без `JAZZ_SDK_KEY` обычный `preflight` даёт **FAIL** `env_sdk`. Режим **`live --mock`**: облегчённый preflight и проверка секретов трактуют отсутствие SDK-ключа как **WARN**, не FAIL (офлайн-дым без комнаты).  
Если RTF > 0.7 — снизьте профиль/модель или рассчитывайте на deferred ASR.  
Слабый ПК (2–4 ядра, RAM): [`weak-machine-ru.md`](weak-machine-ru.md) (`JAZZ_ASR_CPU_THREADS`, диск МиБ/ч).  
`live` сам печатает **облегчённый** preflight (только WARN/FAIL); `JAZZ_SKIP_PREFLIGHT=1` отключает.  
Симптомы check id (`disk`, `cpu`, `env_sdk`, `asr_probe`, `power`, …): [`troubleshooting-ru.md`](troubleshooting-ru.md).

Нагрузочная устойчивость **без** комнаты SaluteJazz:

```bat
jazz-scribe.cmd resilience-load --speakers 32
jazz-scribe.cmd chaos-soak --seed 1 --hours 3
```

Подробности: [`chaos-soak-ru.md`](chaos-soak-ru.md).

Self-check/doctor должны подтвердить:

- наличие рабочей Python runtime;
- строки `asr-whisper` / `asr-gigaam` (в portable zip v0.1.21+);
- наличие bridge/package.json и browser bundle;
- доступность записи в `meetings\`, `logs\`, `models\`;
- наличие manifest для моделей или заготовки под него.

Если `self-check` пишет FAIL про faster-whisper (старый zip 0.1.3), из папки приложения:

```bat
runtime\python\python.exe -m pip install "faster-whisper>=1.0" --no-warn-script-location
```

## 5. Профили ASR

После распознавания по умолчанию включена **полировка текста**: числа/даты в цифры и узкий словарь терминов (СалютДжаз, faster-whisper, WebRTC… — встроен в код, **без** файлов). В `transcript.jsonl` поле `text` — после полировки, `raw_text` — сырой ASR (если отличается). Отключить: `--no-asr-polish`.

Расширенные jargon packs (**opt-in**, product default **не** меняется) лежат в portable zip:

| Путь (относительно корня установки) | Назначение |
|-------------------------------------|------------|
| `config\asr_glossary.toml` | Плоская карта вариант→канон (при full-update **сохраняется**, если вы правили) |
| `config\glossaries\manifest.toml` | Манифест builtin-паков |
| `config\glossaries\builtin\*.toml` | Категории IT/Jazz/… (при обновлении **обновляются** из zip) |

```bat
REM Из корня portable (например C:\Users\…\jazz-scribe):
jazz-scribe.cmd glossary explain "задеплоим в кубер" --asr-glossary-file config\glossaries\manifest.toml
jazz-scribe.cmd live … --asr-glossary-file "%CD%\config\glossaries\manifest.toml"
```

Свой user-слой (не в zip): `%USERPROFILE%\.config\jazz-scribe\glossary.toml` или env `JAZZ_SCRIBE_GLOSSARY_FILE`.  

Подобрать кандидатов / объяснить правила:

```bat
jazz-scribe.cmd glossary suggest meetings\last --format json --out candidates.json
jazz-scribe.cmd glossary explain "задеплоим в кубер" --asr-glossary-file config\glossaries\manifest.toml
```

Дизайн packs: [`docs/design/jargon-sets-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/jargon-sets-ru.md). Отчёт polish: `docs/verification/asr-polish-0.1.19-ru.md`.

Дефолт: **`asr=auto`**. Для русского — **GigaAM `v2_rnnt`** (в portable zip v0.1.21+), иначе Whisper. Первый запуск GigaAM скачивает ≈**449 МиБ**.

| Профиль | GigaAM (RU) | Whisper fallback | Когда использовать | Память (ориентир) |
|---------|-------------|------------------|--------------------|-------------------|
| `fast` | `v2_ctc` | `small` | слабый CPU / много спикеров | ~1.5–2 ГБ RAM |
| `balanced` | `v2_rnnt` | `medium` | обычный режим по умолчанию | ~2–3 ГБ RAM |
| `quality` | `v2_rnnt` | `large-v3-turbo` | явный Whisper turbo (~5 ГБ) | до ~5 ГБ RAM |

На SOVA Whisper `large-v3-turbo` хуже `medium` — default Whisper-путь = `medium`. При нехватке RAM: автооткат или `--asr-low-memory`.

```bat
jazz-scribe.cmd live
jazz-scribe.cmd selftest --mode live
jazz-scribe.cmd serve-ingest --asr faster_whisper --asr-profile balanced --asr-low-memory
```

Примеры:

```bat
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd serve-ingest --asr auto --asr-profile fast
```

Веса **не** в zip (архив компактнее). Метаданные / кэш:

```bat
jazz-scribe.cmd --fetch-models --profile balanced
```

Если сеть недоступна, можно заранее положить offline model-pack в `models\`.

## 6. Настройка LLM

### Локальный режим

Предпочтительный вариант для приватности — локальный endpoint на `localhost`
(дефолт продукта для `protocol` / `live --protocol-provider` по-прежнему **`none`** / extractive).

Portable Ollama **без admin** (бинарник не в full-zip):

```bat
REM После заполнения pin в packaging\ollama.manifest.json (sha256 владельцем):
jazz-scribe.cmd llm ollama-install
jazz-scribe.cmd llm ollama-serve
jazz-scribe.cmd llm pull --model qwen2.5:1.5b-instruct-q4_K_M
jazz-scribe.cmd protocol --meeting-id <id> --provider hybrid
```

Также подходят LM Studio / llama.cpp server. Подробности: [`llm-local.md`](llm-local.md).

В локальном режиме транскрипт остаётся внутри машины пользователя.

### Облачный режим (например, GigaChat)

Используйте только при явном разрешении вашей организации:

- credentials **только** в `.env` / Cursor Secrets (`JAZZ_LLM_API_KEY`);
- явные `--provider gigachat --allow-cloud --base-url https://<gateway>/v1`;
- v1 = OpenAI-compatible gateway (нативный OAuth Sber — отдельно);
- текст транскрипта уходит на внешний endpoint.

Если LLM не нужен, используйте режим `none`.

## 7. Где лежат результаты

Все результаты встречи сохраняются локально в:

```text
meetings\<meeting-id>\
```

Обычно там находятся:

- `participants.json`
- `events.jsonl`
- `transcript.jsonl`
- `transcript.md`
- `chat.jsonl` / `chat.md` — лента чата комнаты (если chat доступен)
- `protocol.json`
- `protocol.md`
- `run_meta.json` — сводка прогона (см. ниже)

Ключевые поля `run_meta.json` после live/finish (issue #52 / schema 2):

| Поле | Смысл |
|------|--------|
| `metrics_schema_version` | `2` после этой поставки; отсутствие = legacy |
| `median_rtf` | медиана real-time factor по ASR-чанкам |
| `p50_latency_ms` / `p95_latency_ms` / `max_latency_ms` | задержка распознавания utterance (ASR compute) |
| `peak_rss_mb` / `rss_mb` | пик и текущий RSS **процесса Python** (семантика schema 1 сохранена) |
| `rss_before_mb` / `rss_growth_mb` | self RSS на старте и рост пика |
| `peak_rss_bridge_mb` / `peak_rss_tree_mb` / `rss_tree_mb` | пик дерева Node+Chromium и self+tree (Windows Toolhelp; `null` без bridge) |
| `rss_probe` | `win_working_set_tree_v1` / `linux_vmrss_tree_v1` / `…_disabled` |
| `max_queue_lag_seconds` / `lost_audio_seconds` | отставание очереди / потерянное аудио |
| `asr_chunks` / `cpu_threads` | число чанков и потоки ASR |

### Память на DLP-ноуте (ручки)

| Ручка | Default | Качество ASR |
|-------|---------|--------------|
| `--asr-profile fast\|balanced\|quality` | `balanced` | **да**, меняет модель (Whisper `small`/`medium`/turbo; GigaAM `v2_ctc`/`v2_rnnt`). Live auto-switch при лаге тоже перезагружает веса |
| `--window-seconds` | `20` (live) | косвенно (сегментация) |
| `--asr-low-memory` | off | **да** (меньший Whisper) |
| `--max-queued-audio-seconds` | `300` (live; env `JAZZ_MAX_QUEUED_AUDIO_SECONDS`) | при overflow — drop audio |
| `JAZZ_ASR_RELEASE_EVERY` | `2` | нет (GC/trim, модель на месте) |
| `JAZZ_RSS_TREE=0` | tree on | нет (только метрики) |
| `JAZZ_RSS_POLL_INTERVAL_MS` | `2000` | нет |
| `--chromium-low-memory` / `JAZZ_CHROMIUM_LOW_MEMORY=1` | **off** | нет на текст; риск WebRTC — opt-in |

`JAZZ_ASR_UNLOAD_IDLE_S` **не** в этом релизе: unload без ленивого reload ломал ASR; перенесено в backlog.

Default `max_queued` для live **не** снижен (300). Значения ≤0 / нечисло в env → fallback 300 с предупреждением; CLI ≤0 — ошибка.

Пер-чанковая `latency_ms` также пишется в `events.jsonl` (`asr_chunk`).

Логи лежат в `logs\`.

## 7.1. Команды `/scribe` из чата встречи

Протоколист читает чат SaluteJazz через официальный `chatPlugin` / `getChatService` и отвечает в чат. Команды работают из **текстового чата**, не из голоса (устная фраза «пауза» пойдёт в ASR как речь). Управление записью:

| Команда | Действие |
|---------|----------|
| `/scribe start` | Гарантировать запись: если пауза — resume; если уже пишем — ack |
| `/scribe pause` | Пауза ASR/PCM (чат продолжается) |
| `/scribe resume` | Возобновить запись |
| `/scribe note <текст>` | Ручная заметка оператора → `manual_notes.jsonl` и секция в `protocol.md` (не в облачный LLM). Текст сводится к **одной строке** (LF/CR и пр. → пробелы), без инъекции заголовков/`---` в markdown |
| `/scribe stop` | Запрос подтверждения выхода (алиас `leave`) |
| `/scribe stop confirm` | Выйти из комнаты (TTL 60 с; также принимает `leave confirm`) |
| `/scribe status` | Краткий статус (состояние, uptime, чат) |
| `/scribe leave` | Запрос подтверждения выхода |
| `/scribe leave confirm` | Выйти из комнаты (TTL подтверждения 60 с) |

Откат парсера команд без остановки live-аудио: `JAZZ_CHAT_ENABLED=0` (команды `/scribe` игнорируются; PCM/ASR как обычно).

### Имя в комнате и режим записи

По умолчанию (`JAZZ_SCRIBE_MODE_IN_NAME=1`) в отображаемом имени протоколиста виден режим:

| Состояние | Пример имени |
|-----------|----------------|
| запись | `🔴 Протоколист (запись)` |
| пауза | `⏸ Протоколист (пауза)` |
| выход | `⏹ Протоколист (выход)` на время leave/Ctrl+C |

Имя в roster меняется **живьём** через внутренний API комнаты Jazz (`update-participant-name` / context `setUserName`; у публичного `JazzRoom` отдельных методов rename нет). В тексте ответов бота в чате режим дублируется префиксом `🔴`/`⏸`/`⏹` — на случай, если клиент Jazz показывает отправителя по снимку имени при входе. Базовое имя для ACL/disclosure — без эмодзи (`JAZZ_BOT_NAME`); префиксы не ломают распознавание «своего» бота. Отключить: `JAZZ_SCRIBE_MODE_IN_NAME=0`. Результат смены имени пишется в `events.jsonl` (`display_name` request + `bridge_status` `display_name_set`/`display_name_failed`) и в консоль/`bridge-*.log`.

### Кто может слать команды (права)

По умолчанию режим **whitelist** с **пустым** списком: из коробки команды отклоняются у всех (включая гостя с `role=member`), ответ в чате: «Команда отклонена: нет прав…».

**Как разрешить оператору «Николай» (рекомендуемый способ, portable):** в `.env` рядом с `jazz-scribe.cmd` добавьте строку и перезапустите `live`:

```env
JAZZ_SCRIBE_OPERATORS=Николай
```

Несколько имён — через запятую: `JAZZ_SCRIBE_OPERATORS=Николай,Антон`.  
Опционально id участника: `JAZZ_SCRIBE_OPERATOR_IDS=WqHQtDyn`.  
Режим: `JAZZ_SCRIBE_COMMAND_ALLOW=whitelist` (по умолчанию) | `owner` | `any`.

**Все участники (по умолчанию выключено):**

```env
JAZZ_SCRIBE_OPERATORS=*
```

Эквивалент: `JAZZ_SCRIBE_COMMAND_ALLOW=any`. При включении в **первом** сообщении бота в чате и в консоли `live` будет явное предупреждение: команды `/scribe` (включая `leave`) доступны любому; `leave` по-прежнему требует `/scribe leave confirm`. Используйте только в доверенных комнатах.

Сравнение имён: без учёта регистра, лишние пробелы сжимаются. Имя должно совпадать с отображаемым в SaluteJazz (как в чате / roster).

Альтернатива — TOML (если подключаете mapping в своих сценариях):

```toml
[chat.commands]
allow = "whitelist"
whitelist_names = ["Николай"]
```

Подробнее: [`docs/config/README.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/config/README.md), [`docs/design/chat-and-control-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/chat-and-control-ru.md).

## 8. Очистка и retention

Старые встречи удаляются вручную, без фонового сервиса:

```bat
jazz-scribe.cmd meetings list
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
```

Проект не удаляет историю встреч автоматически без команды пользователя.

## 9. Этические требования и уведомление участников

- Бот должен быть видимым участником встречи.
- Имя по умолчанию: `Протоколист (запись)`.
- Перед началом встречи организатор обязан предупредить участников о записи/транскрибации и соблюдать внутренние политики компании.
- Скрытая запись и обход пользовательского интерфейса не поддерживаются.

## 10. Важные ограничения

- В SaluteJazz Web SDK есть bot-related типы, но отдельный bot flag в `createSdkToken` отсутствует; статус бота определяется отображаемым именем.
- Проект опирается только на официальный Web SDK и не предназначен для обхода ToS.
- Релизный тег `v0.1.21` (и далее) ставится только с актуального зелёного `main` (release workflow проверяет, что тег указывает на HEAD `main`).
- Live selftest: при зависании смотрите `dual-join-stderr.txt` в каталоге прогона и stage-логи; таймаут: `--timeout` или `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S`. Типовые сбои: [`troubleshooting-ru.md`](troubleshooting-ru.md).
- В portable zip **v0.1.21+** — Python-зависимости Whisper **и** GigaAM; `self-check` показывает `asr-whisper` и `asr-gigaam`.
- Модель Whisper лежит плоско в `models\faster-whisper\<имя>\` (с `model.bin`). GigaAM веса качает пакет при первом RU `auto` (~449 МиБ). Опционально `HF_TOKEN` / `HF_API_KEY` в `.env`.

## 11. Самотест (корпус и TTS)

Модуль самотестирования сверяет эталонный русский текст с распознаванием. Доступны offline, live dual-join path C и `selftest-dual-join` (#71/#72/#73 Done):

- корпусы в `tests\fixtures\selftest\` и packaged fixtures (без ПДн);
- локальный TTS: `espeak-ng` / `piper` / предгенерированные WAV; облачный TTS только по явному opt-in;
- **свои MP3/WAV** без корпуса: `--mp3-dir` или `JAZZ_SELFTEST_MP3_DIR` (см. ниже).

Генерация WAV (если установлен локальный TTS). Корпусы входят в пакет (`jazz_scribe.selftest.fixtures`); опционально `--fixtures-dir` или `%JAZZ_SELFTEST_FIXTURES%`:

```bat
runtime\python\python.exe -m jazz_scribe.selftest.tts_cli --corpus smoke_ru --provider espeak-ng --out-dir meetings\selftest-tts\smoke_ru
```

Живой dual-join (нужен `JAZZ_SDK_KEY`, комната через SDK `createRoom`):

```bat
jazz-scribe.cmd selftest-dual-join
```

Имена в roster: `Спикер (самотест)` и `Протоколист (запись)`. Отчёт без секретов: `meetings\selftest-dual-join-*\dual-join.json`.

Без TTS-бинарника провайдер `silence` пишет валидный 16 kHz mono WAV для пайплайн-смоука (не для измерения WER на речи).

Офлайн-оценка (без комнаты, подходит для CI):

```bat
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru --asr-profile balanced
```

Живой dual-join (нужен `JAZZ_SDK_KEY` в `.env` / Cursor Secrets; комната через `createRoom`):

```bat
jazz-scribe.cmd selftest --mode live --corpus smoke_ru --asr-profile balanced --tts fixture
REM другие корпуса: --corpus meeting_ru | multi_speaker_ru
REM отчёт: WER/CER + stage_timings_ms (chromium/tts/room/asr/score/total_wall_ms)
```

### Самотест на своих записях (MP3-папка)

Без корпуса и TTS: «Спикер (самотест)» играет файлы по порядку, «Протоколист (запись)» пишет.  
Приоритет: `--mp3-dir` > `%JAZZ_SELFTEST_MP3_DIR%` > корпус. Относительный путь — от корня установки (`JAZZ_SCRIBE_HOME`).  
Расширения: `.mp3` `.wav` `.m4a` `.ogg` `.flac` `.opus` (natural sort: `2.mp3` перед `10.mp3`).  
Рядом с `1.mp3` можно положить `1.txt` — тогда для этого файла посчитается WER; иначе WER/CER в отчёте **null** (не 0).

```bat
jazz-scribe.cmd doctor
REM Live (нужен JAZZ_SDK_KEY; URL как у live: --room-url / запрос / --no-ask-url):
jazz-scribe.cmd selftest --mode live --mp3-dir "C:\Users\callm\Music\selftest" --no-ask-url
REM Offline без комнаты (нужен реальный --asr и модель; WAV напрямую;
REM MP3/m4a/ogg/flac/opus — через PyAV из portable, иначе ffmpeg в PATH):
jazz-scribe.cmd selftest --mode offline --mp3-dir "C:\Users\callm\Music\selftest" --asr auto
```

Offline на portable **не требует** `ffmpeg.exe`: декод идёт через PyAV (`av`). Если PyAV недоступен и ffmpeg нет — в отчёте по файлу будет явная ошибка («MP3 не декодирован…»), а не пустой текст без причины.

Дизайн: [`docs/design/selftest-mp3-dir-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/selftest-mp3-dir-ru.md).

Отчёты: `meetings\selftest-*-*\selftest-report.json` и `.md` (без секретов). Пороги: `config\selftest.toml` (`fast` / `balanced` / `quality`). Baseline: `--baseline path\to\selftest-report.json`. Атрибуция двух спикеров: корпус `multi_speaker_ru`.

### Eval loop (автономный цикл ASR)

**Repo-only:** каталог `evals/` и `config/evals.toml` **не** входят в portable zip (нет corpora/state из коробки). Команды `evals …` есть в пакете, но полноценный цикл — из checkout репозитория или после ручного копирования артефактов. Дизайн: https://github.com/ca11mebaraka/jazz-scribe/blob/main/docs/design/autonomous-eval-loop-ru.md

```bat
REM Из клона репозитория (не из zip-only layout):
jazz-scribe.cmd evals loop --smoke --no-update-state
jazz-scribe.cmd evals loop --analyze
jazz-scribe.cmd evals status
jazz-scribe.cmd evals hillclimb --lever glossary_hotwords --max-tier 1
```

Рычаги: `glossary_hotwords`, `yo_to_ye`. Облако не default.

## 12. Минимальный сценарий проверки

Перед живой конференцией на Windows удобнее короткая памятка: [`../live-operator-runbook-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/live-operator-runbook-ru.md) (5 мин, типовые сбои, пакет для разработчика). Вход в комнату — команда **`live`** (алиаса `join` нет).

### Без живой комнаты (mock → расшифровка → протокол)

```bat
jazz-scribe.cmd doctor --no-network
jazz-scribe.cmd simulate --asr mock --meeting-id first-mock
REM default --protocol none = локальный extractive protocol.md;
REM --protocol skip = только transcript без протокола
jazz-scribe.cmd protocol meetings\first-mock
REM эквивалент: protocol --meeting-id first-mock
jazz-scribe.cmd meetings list
```

Готовый пример со скриптом: [`examples/mock-first-meeting/`](../../examples/mock-first-meeting/).

### Живая комната (одна команда)

Из каталога распакованного zip (cmd, без admin):

```bat
copy .env.example .env
notepad .env
REM заполните JAZZ_SDK_KEY и JAZZ_ROOM_URL (или ROOM_ID + ROOM_PASSWORD)

jazz-scribe.cmd self-check
jazz-scribe.cmd fetch-models --profile balanced
jazz-scribe.cmd live
```

На интерактивной консоли `live` (и `selftest --mode live`) спросит **URL конференции**, показав текущий из конфига с маской `?psw=***`. Enter — используется адрес из `.env`/окружения; новый URL действует только на этот процесс (файл `.env` не меняется). Без запроса: `--room-url "https://salutejazz.ru/calls/<id>?psw=…"` или `--no-ask-url` (и всегда без запроса при `--mock` / не-TTY stdin).

`live` по умолчанию использует `--asr auto` (RU → GigaAM при наличии deps). Явный Whisper:

```bat
jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced --asr-low-memory
```

Только запись WAV без ASR (потом offline):

```bat
jazz-scribe.cmd live --asr none
```

В консоли будет пометка «только запись WAV, без распознавания».

- Остановка: **Ctrl+C** — flush transcript + запись протокола в новую папку сессии.
- Артефакты: `meetings\<YYYY-MM-DD_HH-MM-SS>_<комната>\` (`transcript.md`, `transcript.jsonl`, `events.jsonl`, `chat.md`, `protocol.md`).
- Указатель на последнюю сессию: `meetings\LATEST` (см. `jazz-scribe.cmd meetings list`).
- Лог bridge: `logs\bridge-<session-id>.log`.
- Первый live может скачать Chromium в `runtime\browser\` (нужна сеть).
- Первый RU `auto` может скачать GigaAM ≈449 МиБ; Whisper `quality`/turbo — только при явном профиле/модели.

Офлайн-проверка моста без комнаты:

```bat
jazz-scribe.cmd live --mock --asr mock --meeting-id live-mock
```

## 13. Чего не делать

- Не коммитить `.env`, ключи, room password и файлы из `meetings\`.
- Не вставлять секреты в issue, PR, чат или CI logs.
- Не переносить portable-папку в системные каталоги, где потребуются admin-права.
