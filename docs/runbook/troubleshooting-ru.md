# Troubleshooting (практика)

Операторский список по симптомам из релизов 0.1.x. Секреты в issue не вставлять.

| Симптом | Типичная причина | Что сделать |
|---------|------------------|-------------|
| **ENOENT** `SELFTEST_RESULT_JSON` / result file под `bridge/meetings/…` | Node cwd = `bridge/`, относительный путь | Нужен абсолютный path + `mkdir` parent (исправлено в 0.1.20+). Обновите zip; смотрите `dual-join-stderr.txt` |
| Dual-join hang / timeout | leave/UTF-8 pipe / долгий dwell | Увеличить `--timeout` / `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S`; проверить `logs/`; 0.1.16+ drain UTF-8 |
| **Turbo / ~5 ГБ RAM** / OOM / очень медленно | `quality` или явный `large-v3-turbo` | `--asr-profile balanced` (Whisper→`medium`) или `--asr-low-memory` / `fast`; RU `auto`→GigaAM легче |
| **Silence hallucination** (субтитры, «Продолжение следует», мусор на тишине) | Whisper на тихих/коротких чанках | Обновите ≥0.1.x с post-filter; не используйте turbo без нужды; VAD energy; при RU — GigaAM |
| **Windows cp1252** / UnicodeEncodeError на `≈` `—` | Консоль cmd | Launcher задаёт `PYTHONUTF8=1` (0.1.x); не печатать unicode в «сырой» cp1252 pipe |
| Updater: «Отсутствует закрывающий `}`» / `РЎРєР°Р№Р±` / `вЂ”` | `.ps1` UTF-8 **без BOM** (0.1.22–0.1.29); PS 5.1 читает как CP1251 | Распаковать full-zip **0.1.31** поверх установки: [`update-from-0.1.27-bom-ru.md`](update-from-0.1.27-bom-ru.md) |
| `Failed to initialize NumPy` / `_signature_descriptor` после update поверх | Full-merge **без** удаления orphans (numpy 2.x файлы остались при метаданных 1.26.x) | Обновить скрипт updater (tip с orphan-cleanup) и снова `scripts\update-jazz-scribe.cmd -Mode full -Force`; не нужна чистая папка с нуля. Диагностика: `runtime\python\python.exe -c "import numpy,numpy._globals as g; print(numpy.__version__, getattr(g,'_signature_descriptor','MISSING'))"` |
| `FutureWarning: torch.load weights_only=False` (gigaam) | Upstream GigaAM/torch default | На tip подавляется фильтром (`asr_deps`); на ошибку ASR не влияет |
| `WARNING:root:fp16 is not supported on CPU` | Ожидаемо на CPU portable (ctranslate2/faster-whisper) | На tip глушится logging-фильтром; compute остаётся float32 — не дефект |
| `JAZZ_SDK_KEY` missing / live exit 2 | Нет секрета | `.env` рядом с cmd / env / Cursor Secrets; не просить ключ в чат |
| Пустой транскрипт, roster есть | PCM не идёт / pause / старый headless mute | `events.jsonl` на `set_pcm_capture`; bridge log; обновление после #20 |
| PCM глитчи / тишина после обновления capturer | AudioWorklet / fallback | Env `JAZZ_PCM_CAPTURER=auto\|worklet\|scriptprocessor` (default `auto`). Kill-switch: `scriptprocessor`. Режим `worklet` — hard-fail без SP. Смотреть `pcm_capturer_ready` / `pcm_capturer_fallback` в `events.jsonl` (#56) |
| `/scribe` «нет прав» | Пустой whitelist | `JAZZ_SCRIBE_OPERATORS=Имя` в `.env` |
| `/scribe` не реагирует | `JAZZ_CHAT_ENABLED=0` / chat unavailable | Проверить env; без чата live PCM/ASR всё равно идёт (`chat_unavailable`) |
| Заметка не в протоколе | Не было `/scribe note` / protocol до note | Смотреть `manual_notes.jsonl`; секция «Заметки оператора» после сборки `protocol.md` |
| GigaAM не выбирается при `auto` | Нет `[asr-gigaam]` (zip &lt;0.1.21) | Обновить portable 0.1.21+ или `pip install` extras; смотреть fallback-сообщение |
| Первый RU-запуск «висит» на сети | Download GigaAM ~449 МиБ | Дождаться / `fetch-models`; offline pack в `models/` |
| `display_name_failed` | API rename комнаты | Имя всё же в join `userName` + префиксы в чате; смотреть `bridge_status` |
| Jev skipped / fail | Нет `TYPESAFE_API_KEY` или Selectel error | Ключ в Secrets; CLI/nightly — opt-in/best-effort; **релизный** `jev-acceptance.yml` без ключа **красный**; не слать chat-completions на `/decisions` |
| SOVA fetch fail в nightly | HF/сеть | Ожидаемо non-blocking; `evals fetch-corpus sova --force` локально |
| Release workflow reject tag | Тег ≠ HEAD `main` | Переставить тег на актуальный green `main` |
| PR create **403** | Нет прав App на PR | Прямой push в `main` по [ADR-0011](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/adr/0011-direct-push-main.md) |
| **ASR упал на сегменте** / `asr_error` в events | Исключение в движке ASR | Очередь продолжает; смотрите `hint` в событии. Снизьте `--asr-profile` / перезапустите live |
| **Очередь ASR переполнена** / рост `lost_audio_seconds` | Backlog > `max_queued_audio_seconds` | `--asr-profile fast`, меньше говорящих; уже записанный транскрипт сохранён |
| **Мало места на диске** / не пишется log | Disk full / права | `meetings purge --older-than-days …`; логи ротируются (~5 МиБ × 3) |
| Путь с **кириллицей/пробелами** / нет записи | ACL / антивирус | Домашний каталог пользователя; исключить `runtime\\browser` и `meetings/` |
| Chromium не стартует | Карантин антивируса | См. сообщение `chromium_blocked`; переустановить Playwright Chromium |
| Ctrl+C / закрытие окна | Нормальный stop | Должны обновиться `transcript.md` + `run_meta.json`; иначе смотреть `logs/bridge-*.log` |
| `self-check` WARN cp1252 | Консоль не UTF-8 | `jazz-scribe.cmd` / `PYTHONUTF8=1` / `chcp 65001` |
| `self-check` WARN Chromium | Нет chrome под `runtime/browser` или stub | Исключения антивируса + reinstall Playwright Chromium |
| `doctor` FAIL `missing bridge package` | Запуск с пустым `--app-home` / не portable | Запускайте из корня zip или клона; `doctor` без чужого `--app-home` |
| `protocol: the following arguments are required: --meeting-id` | Старая привычка передать только путь без поддержки | В 0.1.22-кандидате: `protocol meetings\<id>`; или `--meeting-id` |
| `simulate --protocol none` «всё равно пишет protocol» | `none` = extractive, не «выкл» | Чтобы не писать: `--protocol skip` |
| attribution_accuracy низкая | Путаница имён / overlap | Корпуса `three_speakers_ru` / `five_speakers_ru` / `interruptions_ru`; смотреть speaker_map |
| Одна фраза сразу на двух спикерах / ложная атрибуция | Акустическое эхо с колонок на чужой микрофон; границы ASR чуть разъехались | Фильтр эха: точное совпадение ≥15 симв.; нечёткое для реплик ≥10 токенов (Jaccard ≥ 0.80, окно ~2 с по `captured_at`); короткая полоса 4–9 токенов только при Jaccard ≥ 0.90 и окне ~2 с или перекрытии ≥ 0.5 с. Хоровые «да»/«ну да» и короткие живые реплики с лишним словом остаются. Смотреть `echo_suppressed_count` в метриках; наушники вместо колонок снижают эхо |
| GigaAM OOM / RSS ~2 ГБ | Норма для v2_* на CPU | `--asr-profile fast` (ctc) или Whisper fallback; не держать параллельно turbo |
| Длинная реплика >25 с | GigaAM longform threshold | Portable stitch 20 с / 0.5 с overlap / pause-snap ±1 с (без pyannote); см. `long-meeting-sim` |
| RSS «растёт» на длинной встрече | Часто `ru_maxrss` (пик), не текущий VmRSS | Смотрите `rss_mb` / `peak_rss_mb` (self) и `peak_rss_tree_mb` (Python+Node+Chromium); `rss_plateau_delta_mb` после `long-meeting-sim`. Caps: RTF deque, chat-id set, `release_asr_caches`. Откат дерева: `JAZZ_RSS_TREE=0` |
| DLP съедает ОЗУ / мало WorkingSet | Внешний агент + Chromium | `--max-queued-audio-seconds` (>0; default 300), `JAZZ_ASR_RELEASE_EVERY`, opt-in `--chromium-low-memory`. Unload idle ASR — backlog (нет reload). Замер: `scripts/measure_rss_components.py` |
| Bridge упал mid-meeting (код ≠0) | Chromium / сеть / leave | Частичный `transcript.md` сохранён; `live --meeting-id <тот же>` допишет папку; затем `protocol` |
| WER резко хуже на live, чем на файле 16 кГц | Capture 48 кГц без ресемпла | Обновить bridge (≥wave7): resample→16 кГц; Python gate тоже ресемплит |
| WAV после kill не открывается | Обрезанный RIFF header | `python -c "from jazz_scribe.audio_io import recover_wav_header; recover_wav_header(path)"` |
| Две встречи: port already in use | Один ingest на 8765 | Второй процесс: другой `--port` / `pick_free_port()`; разные `--meeting-id` |
| Секрет в bridge.log / отчёте | Утечка в exception/argv | Проверить `scan_artifacts_for_secrets`; status-only печатает только presence/length |
| Очередь ASR растёт / `asr_mode=deferred` | CPU overload / медленный decode | Норма под нагрузкой; PCM в `deferred_pcm/`; catch-up на leave/Ctrl+C; или `--asr-profile fast` |
| 2+ встречи на одной машине | Общий порт / общая папка | Разные `--meeting-id` и `--port`; пул ASR шарит только веса |
| `preflight` FAIL `disk` / `hours_wav≈` ниже `--hours` | Мало места под WAV | `meetings purge`; цель `--hours` (default 3); 16 кГц mono ≈ 115 МиБ/ч |
| `preflight` FAIL `env_sdk` | Нет `JAZZ_SDK_KEY` / `_FILE` | `.env` рядом с cmd / Secrets; значения не печатаются. На `live --mock` отсутствие ключа — **WARN**, не FAIL |
| `preflight` WARN `env_room` / `env_password` | Нет URL/пароля комнаты | Заполнить до live; WARN не блокирует dry `--mock` |
| `preflight` FAIL `node` / `bridge_package` | Нет Node / не portable layout | Запуск из корня zip; `runtime\node` |
| `preflight` WARN `bridge_deps` / `bridge_bundle` | Неполный `node_modules` / bundle | `npm ci` в bridge или переустановить zip |
| `preflight` WARN `ram` / `models` | Мало RAM / нет весов | `--asr-profile fast` / `--asr-low-memory`; `fetch-models` |
| `preflight` WARN RTF>0.7 (`asr_probe`) | ПК медленный для live ASR | `--asr-profile fast` / `JAZZ_ASR_CPU_THREADS` / `--asr-low-memory` / deferred; [`weak-machine-ru.md`](weak-machine-ru.md) |
| `preflight` WARN/FAIL `cpu` | Мало физ. ядер | ≥2 ядра (лучше 4); 1 ядро — не live; см. weak-machine |
| `preflight` FAIL `salutejazz_dns` / `salutejazz_tls` | Сеть/прокси до SaluteJazz | VPN/firewall; `--no-network` / `--mock` для локальной проверки |
| `preflight` WARN `power` | Windows StandbyIdle ≠0 | `powercfg /change standby-timeout-ac 0`; иначе сон mid-meeting |
| `preflight` FAIL `meetings_perms` | Нет записи в `meetings/` | ACL / антивирус; домашний каталог пользователя |
| Ноутбук ушёл в сон mid-meeting | Windows StandbyIdle | `preflight` WARN `power`; `powercfg /change standby-timeout-ac 0` |
| `peak_rss_mb` «скачет» / assert flake на Win | HWM vs текущий RSS; старый ctypes | Tip: typed `GetProcessMemoryInfo`; смотрите `rss_mb` + `rss_plateau_delta_mb`, не только HWM `ru_maxrss` |
| `run_meta.json` обрезан / JSON error | Crash mid-write | `finish()` восстанавливает метрики; запись атомарная (tmp+replace) |
| ENOSPC при WAV / ASR | Диск полный | `asr_error` + RU `disk_full`; очередь жива; `meetings purge` |
| Высокий lag / RTF при 4 треках | CPU занят Chromium/LLM | `contention-sim --cpu-contention-threads 8`; снизьте профиль / `max_queued_audio_seconds` |
| Смешанная речь RU+EN | Нужен switch движка | `--asr language_router` / `--mixed-language`; RU→GigaAM, EN→Whisper |
| Ingest socket closed mid-meeting | Сеть / proxy / sleep | Bridge `runSessionWithReconnect` (exponential); смотрите `bridge_reconnected` в events |
| Traceback в stderr при peer RST (Windows) | `logging.emit` на закрытый stream после disconnect | Нормальный disconnect не должен печатать Traceback (≥`13fc88a`); DEBUG `ingest peer disconnected` — ок; иначе смотрите `test_ingest_disconnect` |
| Нет PCM после unmute / network flap | Track ended без re-attach | join_host: `audio_track_ended` → requeue; leave освобождает capturer |
| `/scribe` спам / отказ | Rate limit | По умолчанию ~12 команд/мин на участника; ответ «Слишком много команд» |
| Подозрительные имена / chat XSS | Injection в display name | `chat_sanitize` снимает controls/`<script>`/prompt-markers |
| Live-лог: `[warn] asr_queue_lag` | Порог `JAZZ_ALERT_LAG_SECONDS` (8) | Снизьте профиль / нагрузку; см. `run_meta` |
| Live-лог: `asr_mode_changed … deferred` | CPU/очередь/RSS overload | Запись идёт без live ASR; WAV в `deferred_pcm/`; catch-up на `finish`. `JAZZ_AUTO_DEFER_ASR=0` отключает авто |
| `asr_timeout` в events | Сегмент > `JAZZ_ASR_TIMEOUT_SECONDS` | Сегмент пропущен, запись продолжается; снизьте профиль / окно |
| `word_attribution_accuracy` низкая | Overlap / быстрая смена | Корпус `interruptions_ru`; рычаги window/VAD/`silence_ms`; цель ≥0.90 overlap, ≥0.95 balanced |
| Bridge unhandledRejection | Сбой промиса в SDK/mock | `process_guards` логирует, сессию не убивает |
| Имена участников не правятся в ASR | Нет glossary участников | `--participants` / `--participants-file` или дождитесь `participant_joined` (dynamic polish) |
| Selftest live без GigaAM | Нет `[asr-gigaam]` | Portable zip / `pip install jazz-scribe[asr-gigaam]`; отчёт покажет fallback Whisper |
| Long-sim overflow / lag | После deferred/watchdog | `tests/test_wave6_resilience.py` gates; снизьте бюджет или `max_queued_audio_seconds` |
| SIGTERM убивает без протокола | Нет handler | `live.py` ловит SIGTERM/SIGINT → finish + protocol |

См. также: [`../live-operator-runbook-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/live-operator-runbook-ru.md) (шпаргалка на лайв), [`README.md`](README.md), [`asr-and-bridge.md`](asr-and-bridge.md), [`user-guide-ru.md`](user-guide-ru.md), [`../verification/qa-night-live-2026-12-06-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/verification/qa-night-live-2026-12-06-ru.md).
