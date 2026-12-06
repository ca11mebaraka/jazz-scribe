# Тест-кейсы use cases (утро 7 декабря 2026)

Пакет на этом `main`: **0.1.22** и фикс чтения wav без ffmpeg (`0e879b6`, PR 117).
Кандидат **0.1.23** собирается в PR 118 — эти кейсы его не ждут и тег не ставят.

Колонка «где»:

| Где | Смысл |
|-----|--------|
| CI | Linux, без секретов комнаты и без машины заказчика |
| Win | Распакованный portable zip, Windows 10/11, без прав администратора |
| Live | Живая конференция SaluteJazz. Секреты только в локальном `.env`, в отчёт не копировать |

Код выхода CLI: `0` успех, `1` логический fail, `2` ошибка использования. Сообщения об ошибках на русском, traceback только с `--debug`. `doctor --json` печатает секреты только как set/missing.

Команды ниже — `jazz-scribe` из исходников (`python -m jazz_scribe`) или `jazz-scribe.cmd` из zip. Каталоги `meetings/` для CI создавать во временной папке (`--meetings-root`), не в репозитории.

## 1. Команды

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| CMD-01 | `--version`, `--help` | Версия `0.1.22`, список команд, код 0 | CI, Win |
| CMD-02 | `nosuch` | stderr с подсказкой «возможно, вы имели в виду», код 2 | CI |
| CMD-03 | `doctor --no-network` и `doctor --json --no-network` | Код 0 или 1 по FAIL; в JSON нет значений секретов | CI, Win |
| CMD-04 | `preflight --asr mock --no-network --no-asr-probe` | Отчёт диск/RAM/модели без DNS и без прогона ASR. Без ключа код 1 и FAIL `env_sdk`, значение ключа не печатается. Другие локальные проверки (нет `node`) тоже могут дать FAIL | CI |
| CMD-05 | `preflight --url https://salutejazz.ru` | DNS/TLS без пароля комнаты. Не печатать URL с паролем | Win |
| CMD-06 | `completion bash` | Скрипт содержит `self-check`, `live`, `selftest`, `glossary` | CI |
| CMD-07 | `simulate --asr mock --meeting-id qa-mock` затем `protocol <папка>` затем `meetings list` | `transcript.md`, `protocol.md` с разделами «Участники», «Решения», «Договорённости»; встреча в списке | CI |
| CMD-08 | `meetings purge --meeting-id qa-mock` без `--yes` | Ничего не удалено, код не 0 | CI |
| CMD-09 | `meetings purge --meeting-id qa-mock --yes` | Папка удалена | CI |
| CMD-10 | `load-sim --speakers 3 --rounds 2 --asr mock` | Код 0, артефакты встречи | CI |
| CMD-11 | `chaos-soak --ci-short --seed 1` | Код 0, в отчёте есть инварианты | CI |
| CMD-12 | `evals status` и `evals loop --smoke --no-update-state` | T0 golden, `evals/state.json` не переписан | CI |
| CMD-13 | `live --mock` | Не запускать вслепую: процесс живёт до Ctrl+C. Смоук моста — отдельные тесты bridge | CI (юнит), Win |
| CMD-14 | `fetch-models --profile balanced` | Качает веса. На ночном CI не гонять. Утром — если моделей ещё нет | Win |

Опечатки и коды: `tests/test_cli_help_regression.py`, `tests/test_docs_cli_drift.py`.

## 2. ASR auto / GigaAM / Whisper

Продукт: у `live` и `selftest --mode live` движок по умолчанию **`auto`**. У остальных команд CLI default — **`mock`**. Для `ru` / `ru-*` auto сначала GigaAM, иначе Whisper, иначе mock. Для не-RU сначала Whisper.

| Профиль | GigaAM | Whisper |
|---------|--------|---------|
| fast | `v2_ctc` | `small` |
| balanced | `v2_rnnt` | `medium` |
| quality | `v2_rnnt` | `large-v3-turbo` |

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| ASR-01 | Сборка движка `auto` + `language=ru` при обоих extras | Выбран gigaam, whisper не грузится | CI (мок импорта) |
| ASR-02 | `auto` + `ru`, gigaam не импортируется | Fallback на faster_whisper, затем mock | CI |
| ASR-03 | `auto` + `en` | Сначала whisper, потом gigaam | CI |
| ASR-04 | `--asr none` | Только WAV, реплик ASR нет | CI |
| ASR-05 | `--asr gigaam` без пакета | Понятный ImportError, не traceback без `--debug` | CI |
| ASR-06 | `live` без `--asr` | В argparse default `auto`, не `mock` | CI |
| ASR-07 | Речь RU на portable, `live` без флага ASR | В `run_meta` / логе движок gigaam и модель `v2_rnnt`, если extra установлен. Иначе сообщение про fallback на Whisper `medium` | Live |
| ASR-08 | `live --asr faster_whisper --asr-profile balanced` | Движок whisper, модель `medium`. Не подменять на GigaAM | Live |
| ASR-09 | `live --asr faster_whisper --asr-profile quality` | Модель `large-v3-turbo`, ориентир ~5 ГБ RAM. На слабой машине не делать утром | Live |
| ASR-10 | Длинная реплика >25 с на GigaAM | Нарезка ~20 с, overlap 0.5 с, текст сшит, процесс жив | CI (юнит), Live |
| ASR-11 | Вход 48 кГц (WebRTC) | Ресэмпл в 16 кГц до ASR, предупреждение о частоте один раз | CI, Live |

Автотесты: `tests/test_asr_factory_auto_edges.py`, `tests/test_gigaam_defaults.py`, `tests/test_asr_profiles.py`.

## 3. Чтение wav без ffmpeg и sox (WinError 2)

Portable zip не содержит `ffmpeg` и `sox`. gigaam 0.1.0 вызывает их из `load_audio` и на Windows падает с WinError 2, хотя wav уже записан. Чтение — stdlib `wave`, запасной путь `soundfile` только если модуль уже стоит. Subprocess не запускается.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| WAV-01 | `shutil.which("ffmpeg")` и `which("sox")` равны None, в том числе `*.exe` | Чтение PCM16 mono не зовёт subprocess | CI |
| WAV-02 | Штатный `load_audio` кидает `OSError` errno 2 | `GigaAMEngine` всё равно возвращает текст и восстанавливает штатный loader | CI |
| WAV-03 | Файл `Документы Jazz/спикер 1.wav`, 48 кГц stereo не нужен: mono 48 кГц | Ресэмпл в 16 кГц, без ffmpeg | CI |
| WAV-04 | Реплика >25 с (~26 с PCM) | Два и больше чанка через wave-loader, не через sox | CI |
| WAV-05 | Не-PCM16 и нет soundfile | `OSError` с текстом `soundfile is not installed`, не WinError 2 от ffmpeg | CI |
| WAV-06 | Утро: `live` на zip, в PATH нет ffmpeg/sox | Реплика попадает в `transcript.md`. В логе нет `WinError 2` и нет «Не удается найти указанный файл» | Win, Live |

Автотесты: `tests/test_gigaam_wav_loader.py`.

## 4. Self-check

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| CHK-01 | `self-check` и `--self-check` из каталога исходников | Строки версии, python ok, asr mock. Код 0, если раскладка читается | CI |
| CHK-02 | `self-check` из распакованного zip v0.1.21+ | Строки `asr-whisper` и `asr-gigaam`, bridge bundle, запись в `meetings/`, `logs/`, `models/` | Win |
| CHK-03 | Каталог с пробелом и кириллицей, не `Program Files` | Проверка пути проходит, admin не требуется | CI, Win |
| CHK-04 | `doctor` на том же каталоге | self-check плюс диск, ffmpeg (может быть missing — это не FAIL само по себе), секреты set/missing | Win |

Автотесты: `tests/test_self_check_windows.py`, `tests/test_packaging_self_check.py`, `tests/test_doctor.py`.

## 5. Selftest offline

Без комнаты. Default offline — сверка корпуса с самим собой, если не задан реальный `--asr` и нет `--hyp-jsonl`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| STO-01 | `selftest --mode offline --perfect-hyp --corpus smoke_ru --asr-profile balanced` | `pass=True`, wer 0, код 0, `selftest-report.json` без секретов | CI |
| STO-02 | `--corpus meeting_ru` с `--perfect-hyp` | Код 0 | CI |
| STO-03 | `--require-audio` без wav корпуса | Код не 0, понятная ошибка | CI |
| STO-04 | `--tts silence` | Валидный 16 кГц mono WAV, не метрика WER речи | CI |
| STO-05 | Offline с `--asr gigaam` или `faster_whisper` на реальных wav | Только утром, если веса уже скачаны. Ночью модели не качать | Win |

## 6. Selftest live

Нужен `JAZZ_SDK_KEY` в `.env`. Комната создаётся через SDK `createRoom`, не через комнату заказчика. Имена: `Спикер (самотест)` и `Протоколист (запись)`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| STL-01 | `selftest --mode live` без ключа и без `JAZZ_SDK_KEY_FILE` | Код 2, в отчёте `JAZZ_SDK_KEY missing`, Chromium не запускается, значения ключа нет | CI |
| STL-02 | `selftest-dual-join` без ключа | То же, код 2 | CI |
| STL-03 | `selftest --mode live --corpus smoke_ru --asr-profile balanced --tts fixture` | Отчёт: pass, WER, `remote_max_rms` > 0, `stage_timings_ms`. ASR строка `gigaam/v2_rnnt`, если GigaAM установлен. Секретов в json нет | Live |
| STL-04 | Зависание | Смотреть `dual-join-stderr.txt`. Таймаут: `--timeout` или `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S` | Live |
| STL-05 | `selftest --mode live --corpus multi_speaker_ru` | Две роли не склеиваются в одного спикера | Live |

Ночью STL-03 и STL-05 не запускать: это живая комната.

## 7. Протокол и итоги

Default провайдер — `none` (extractive, локально). Облако только с `--allow-cloud`. CLI `--provider`: `none`, `openai_compatible`, `ollama`, `hybrid`, `gigachat`. `hybrid_v2` есть в eval-скрипте, не в этом флаге CLI.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| PRT-01 | `protocol` по папке simulate, без флагов | `protocol.md` и `protocol.json`. Разделы: Участники, Краткое резюме, Ключевые обсуждения, Решения, Договорённости, Открытые вопросы. Режим extractive | CI |
| PRT-02 | `--provider gigachat` без `--allow-cloud` | Код 2, текст про `allow_cloud`, это не «неожиданная ошибка» | CI |
| PRT-03 | `--provider openai_compatible --base-url http://example.com` без `--allow-cloud` | Отказ: удалённый URL требует allow_cloud | CI |
| PRT-04 | `simulate --protocol skip` | Транскрипт есть, протокол не пишется | CI |
| PRT-05 | После Ctrl+C на `live` | Новая папка сессии, `protocol.md`, `meetings/LATEST` указывает на неё, `run_meta.json` содержит `median_rtf`, `peak_rss_mb` | Live |
| PRT-06 | Локальный Ollama, `hybrid` на loopback | Протокол собирается. Облако не включать. Если Ollama нет — кейс пропустить, не ставить облако | Win |

Золотые сплиты: `tests/test_protocol_golden_suite.py` и соседние `test_protocol_round*.py`.

## 8. Чат и команды

Префикс `/scribe`. По умолчанию whitelist пустой: команды отклоняются. Имя бота: `Протоколист (запись)`, с режимом в имени (`JAZZ_SCRIBE_MODE_IN_NAME=1`).

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| CHT-01 | Обычное сообщение не с `/scribe` | Попадает в `chat.jsonl` и `chat.md`, запись не ставится на паузу | CI |
| CHT-02 | `/scribe pause` от имени не из whitelist | Ответ «Команда отклонена: нет прав», запись продолжается | CI |
| CHT-03 | `JAZZ_SCRIBE_OPERATORS=Николай`, команда от «Николай» | pause → «Запись на паузе»; PCM на паузе не идёт в ASR; чат пишется; resume возвращает запись | CI, Live |
| CHT-04 | `/scribe status` | Строка статуса: состояние, uptime, чат | CI, Live |
| CHT-05 | `/scribe leave` затем в течение 60 с `/scribe leave confirm` от того же участника | Выход, протокол сохранён. Чужой confirm или confirm после TTL не выходит | CI |
| CHT-06 | Сообщение самого бота с `/scribe` | Не исполняется | CI |
| CHT-07 | 13 команд за минуту от одного участника | Ответ про защиту от спама, лимит 12 | CI |
| CHT-08 | Приватное сообщение при default | Не пишется (`store_private` выключен) | CI |
| CHT-09 | `JAZZ_SCRIBE_OPERATORS=*` | Первое сообщение бота содержит предупреждение, что команды доступны всем; leave всё равно требует confirm | CI, Live |
| CHT-10 | На живой комнате: пауза, статус, resume от оператора из `.env` | Имя в roster меняется (пауза/запись). В `events.jsonl` есть `display_name`. Ответ в чат комнаты виден людям | Live |

Автотесты: `tests/test_scribe_commands.py` и тесты pipeline pause/resume.

## 9. Глоссарий

Packs не входят в product default. Сеть не используется.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| GLO-01 | `glossary explain "задеплоим в кубер"` | Код 0, текст или json, без сети | CI |
| GLO-02 | `glossary explain … --asr-glossary-file config/glossaries/manifest.toml` | Срабатывают правила pack. Без `--asr-glossary-fuzzy` нечёткое исправление выключено | CI |
| GLO-03 | `glossary suggest <локальные txt>` | Кандидаты на stdout, известные термины исключаются | CI |
| GLO-04 | `simulate --asr mock --participants "Анна|Аня"` | Имя попадает в динамический glossary, нейтральный текст не ломается | CI |
| GLO-05 | Утро: `--asr-glossary-file` на `live` только если заказчик явно просил pack. Иначе default polish | В `transcript.jsonl` поле `text` после полировки, `raw_text` — сырой ASR, если отличается | Live |

## 10. Обрыв сети и долгая запись

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| NET-01 | Сценарий `run_network_drop_scenario` на каталоге `Документы Jazz` | До обрыва есть реплики; после `bridge_reconnected` их не меньше; `protocol.md` собран; состояние `left` только после finish | CI |
| NET-02 | `chaos-soak --ci-short` | Среди видов есть `network_drop` (на seed, где он выпал) | CI |
| NET-03 | Живой обрыв Wi-Fi на 10–20 с и возврат | Бот остаётся или переподключается, уже сказанное не пропадает, новые реплики дописываются. Секреты в логе не появляются | Live |
| LNG-01 | `run_long_meeting_scenario` 3 ч ускоренно, mock | RSS ограничен, артефакты не раздуваются, лог ротируется, протокол есть | CI |
| LNG-02 | Живая встреча от 30 мин, лучше ближе к часу | `run_meta.json`: `max_queue_lag_seconds`, `lost_audio_seconds`, `peak_rss_mb`. Папка сессии не пустеет при Ctrl+C | Live |

Автотесты: `tests/test_live_scenarios_night.py`.

## 11. Упаковка Windows и обновление

Полный zip на Linux не собирается (нужен `windows-latest`, GigaAM/torch в release workflow). Ночью — статические проверки скриптов и self-check. Утром — распакованный кандидат, когда его положит агент 0.1.23. Этот каталог тег не создаёт.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| WIN-01 | Распаковать zip в `%USERPROFILE%\Apps\jazz-scribe`, не в Program Files | Рядом `jazz-scribe.cmd`, `runtime\python`, `runtime\node`, `bridge`, `models`, `meetings`, `logs` | Win |
| WIN-02 | `jazz-scribe.cmd --self-check` | Код 0, строки `asr-whisper` и `asr-gigaam` | Win |
| WIN-03 | Каталог с пробелом и кириллицей | doctor / self-check / simulate проходят | Win |
| WIN-04 | `scripts\update-jazz-scribe.cmd -DryRun` | Код 0, без скачивания. Скрипт сохраняет `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env` | Win |
| WIN-05 | В zip нет бинарников ffmpeg и sox | WAV-06 проходит | Win |
| WIN-06 | Статический разбор `scripts/update-jazz-scribe.ps1` | Параметры, zip-slip, коды выхода, сохранение пользовательских каталогов | CI |

Автотесты: `tests/test_update_jazz_scribe.py`, `tests/test_windows_paths_resilience.py`, `tests/test_windows_round5.py`.

## 12. Круг 2 — края, которые первый прогон не закрывал

Пути с пробелом и кириллицей (`Документы Jazz`). Автотесты: `tests/test_morning_gap_round2.py`. Продуктовых решений в этом круге нет: поведение зафиксировано как есть.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| WAV-07 | Пустой файл и обрубок `RIFF` в `read_wav_pcm16_mono` | `OSError`, ffmpeg и sox не запускаются | CI |
| WAV-08 | Валидный wav из нулей и wav только с заголовком (0 кадров) | Тишина читается как нули; пустой буфер даёт пустой тензор, без subprocess | CI |
| WAV-09 | Ровно 400_000 семплов @ 16 кГц и 400_001 | Граница 25 с: одно окно; один лишний семпл — два и больше чанка | CI |
| LNG-03 | План окон на 3 часа @ 16 кГц, без выделения PCM | Больше 500 окон, каждое ≤ 25 с, покрытие от 0 до конца | CI |
| LAT-01 | `LATEST` пустой или из пробелов; `LATEST` — каталог с файлом | Указатель `None`; запись в каталог не удаётся (Linux `IsADirectoryError`, Windows `PermissionError`), файл внутри не удалён | CI |
| LAT-02 | Два писателя подряд и два потока; имя `Встреча 1/черновик`; `CON` | Последний целый id побеждает; кириллица остаётся, `/` → `-`; `CON` становится `meeting` | CI |
| ASR-12 | `note_queue_lag(25)` после `recording_state=left` | Профиль не меняется, события `asr_profile_changed` нет | CI |
| ASR-13 | Роутер: участник «Анна» сначала ru, затем `set_participant_language(..., en)` | Первая реплика GigaAM-движка, вторая Whisper, без пересоздания сессии | CI |
| SES-01 | Запись строки, обрыв jsonl посередине, новый `MeetingStore` того же id | Строка до падения и строка после на месте, битая строка пропущена | CI |
| SES-02 | Два `MeetingStore` на одном корне: «сессия А» и «сессия Б» | Транскрипты не смешиваются, каталоги разные | CI |
| WHP-01 | Нулевой `model.bin` и незавершённый HF-stub `models--…` | Пустой вес считается отсутствующим; полный stub не удаляется, пустой удаляется; токен не печатается | CI |
| WHP-02 | `snapshot_download` падает 5 раз, в окружении HF-токен | Ошибка про сеть, значение токена нет ни в тексте, ни в логе | CI |
| CFG-01 | `config/jazz-scribe.toml` в UTF-16, затем валидный TOML; `tomllib` вернул не таблицу | Битый файл → уровень INFO из default; валидный → DEBUG из toml; не-таблица игнорируется | CI |
| NET-04 | `post_json`: первый вызов `URLError`, второй 200; отдельно HTTP 404 | Обрыв и возврат: второй ответ принят. 404 не повторяется. Тело и `Authorization` в лог не попадают | CI |
| GLO-06 | Глоссарий `Документы Jazz/глоссарий команды.toml` в UTF-16, затем валидный | `soft=True` — пустой pack; `soft=False` — ошибка чтения; валидный TOML даёт канон `GigaAM` | CI |

## 13. Круг 3 — консоль, Ctrl+C, команды, диск, откат, ASR, длинные имена

Автотесты: `tests/test_morning_gap_round3.py`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| CON-01 | `_console` при stdout cp866 и cp1251, строка с «Анна», тире и эмодзи | Первая запись содержит «Анна», без эмодзи, и кодируется строго в эту кодовую страницу | CI |
| SIG-01 | `KeyboardInterrupt` внутри ожидания моста | `_wait_bridge` возвращает код 0 и `bridge_died` ложь. `finish` делает вызывающий `finally`, этот тест его не строит | CI |
| CHT-11 | `/scribe` с `;`, NUL, переводом строки, лишним аргументом, `<script>`, обратными кавычками | Команда не принимается и не даёт pause/resume/leave. Обычный `/scribe pause` в пробелах принимается | CI |
| DSK-01 | Ротация лога, `Path.replace` бросает ENOSPC | Функция возвращает false, исходный файл на месте | CI |
| UPD-01 | Разбор `scripts/update-jazz-scribe.ps1` | Вызов `Invoke-Rollback -InstallDir` стоит в catch до объявления функции, `throw` после вызова. Ветка `added` делает `Remove-Item`, копия идёт через `Copy-Item -LiteralPath $bak` | CI |
| ASR-14 | Первый `transcribe` бросает, второй возвращает текст | В событиях `asr_error`, в транскрипте только вторая реплика, счётчик ошибок 1 | CI |
| NAM-01 | Комната из кириллицы длиннее 120 символов, ASCII-комната длиннее 40, имя с переводом строки и NUL в начале | Кириллический id кончается на `_live`. ASCII-хвост ровно 40 символов. Папка хранит кириллицу и не длиннее 120. В имени нет перевода строки и NUL, старт `<script` вырезан, длина не больше 120 | CI |

## 14. Круг 4 — одна встреча на моках

Автотест: `tests/test_morning_gap_round4.py`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| E2E-01 | На пути `Документы Jazz`: старт, вход «Анны», речь ровно в окно, чат, `/scribe pause`, речь на паузе, `/scribe resume`, речь «решили…», `finish`, протокол. Затем `_prepare_live_session` на том же id | После `finish` ровно две реплики, речь на паузе не попала. Чат хранит обычное сообщение. Состояния: paused, recording, left. В протоколе решение «перенести релиз на пятницу». Пауза шлёт `set_pcm_capture` `enabled: false`, resume — `true`. `LATEST` пишет подготовка живой сессии, не тест | CI |

## 15. Круг 5 — лимит чата не превращает хвост в команду

Автотест: `tests/test_morning_gap_round5.py`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| CHT-12 | Сообщение `/scribe pause`, пробелы до лимита, за лимитом слово `now`. Отдельно ровно `DEFAULT_TEXT_MAX` букв «я». Отдельно `<script>/scribe pause` | Запись не ставится на паузу. В чате нет `now` и нет `<script`, у длинной строки есть `…`. Ровно лимит букв «я» хранится без `…` | CI |

## 16. Круг 6 — смена частоты посреди реплики

Автотест: `tests/test_morning_gap_round6.py`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| DEV-01 | Фиксированное окно: «Анна» 0,4 с на 16 кГц, затем 0,5 с на 48 кГц, «Борис» копит 16 кГц. VAD: тот же разрез, второй говорящий, и тишина после ровно `max_utterance_s` | 16 кГц уходит своей длиной и частотой, 48 кГц отдельно и без этих байт. Буфер Бориса не сбрасывается. Тишина после точного разреза не становится репликой при смене частоты | CI |

## 17. Круг 7 — повторный вход и рестарт процесса

Автотест: `tests/test_morning_gap_round7.py`.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| REJ-01 | На пути `Документы Jazz`: речь, leave, поздний кадр, join с новым именем, речь, `finish`, новый `MeetingPipeline` на той же папке, ещё один join и речь | Поздний кадр остаётся на старом имени. После входа имя новое. Рестарт не стирает строки. `rejoin_count` становится 2 | CI |

## 18. Круг 8 — CLI на пути с пробелом и кириллицей

Автотест: `tests/test_morning_gap_round8.py`. Поведение продукта не менялось.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| SIM-01 | `simulate` дважды на `Документы Jazz` / `встреча утро`: вход, чат, речь, протокол, затем тот же id | Первая расшифровка на месте и файл длиннее. Чат `sim-chat-1` один. У Алисы `rejoin_count` не меньше 1, у Боба тоже. В протоколе есть «Решения» | CI |
| CLI-01 | `protocol` на папку `Документы Jazz/нет такой встречи`. В окружении ключ и пароль комнаты | Код 2. В тексте путь и «папка встречи не найдена». Traceback нет. Значения секретов нет | CI |
| DOC-01 | `doctor --json --no-network`, дом `Иван Петров/Документы Jazz/jazz-scribe portable` | Проверка `microphone` со статусом info и фразой «не зондируется». Значение ключа не печатается | CI |
| STL-06 | selftest offline в `Результаты тестов/selftest offline`. Затем отчёт с `psw=` и паролем комнаты | Оба файла отчёта на месте, в stdout есть `pass=`. Секрет и пароль в файлы не попадают, в тексте остаётся `psw=***` | CI |
| WHP-03 | `Модели ASR/пустая модель`: нулевой `model.bin`. `битая модель`: непустой `model.bin`, пустой `tokenizer.json`, словарь есть | Пустой вес в списке отсутствующих. У битой папки в списке `tokenizer.json`, а не `model.bin` и не словарь | CI |

## 19. Круг 9 — новая папка live не называется продолжением

Автотест: `tests/test_morning_gap_round9.py`. Пустой `transcript.md`, который `MeetingStore` создаёт при старте, больше не считается уже шедшей встречей.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| RES-01 | `live --mock` на `Документы Jazz`: новая папка; затем речь, roster, чат, события, битый json и байты не в UTF-8 | У новой папки сообщения нет. В остальных случаях есть «Продолжение той же папки» и нет «ОШИБКА». Мост не запускается по-настоящему | CI |

## 20. Круг 10 — перебивание, чат, экспорт, кандидат 0.1.23

Автотест: `tests/test_morning_gap_round10.py`. Версия пакета остаётся 0.1.22. Тег не ставится.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| INT-01 | На `Документы Jazz`: Анна копит 0,3 с, Борис закрывает своё окно, Анна добирает 0,2 с | PCM Бориса не попадает в буфер Анны. В транскрипте сначала Борис, затем Анна | CI |
| CHT-13 | 40 коротких сообщений и одно длиннее лимита с хвостом `ХВОСТ` | Все короткие на месте. В чате нет `ХВОСТ`, есть `…`. Реплики не стираются | CI |
| EXP-01 | Протокол в `отчёты встречи`: md, html, json | В трёх файлах оба имени и решение «перенести релиз на пятницу» | CI |
| UPD-02 | Сравнение версий и имя zip кандидата | 0.1.22 < 0.1.23-rc.1 < 0.1.23. Без `-Prerelease` кандидат в списке релизов пропускается. Пакет в дереве 0.1.22 | CI |

## 21. Круг 11 — битый глоссарий, kick, соло 90 минут, чат, кириллица в экспорте

Автотест: `tests/test_morning_gap_round11.py`. Соло-доклад ускоренный: 90 окон mock по 0,5 с, а не 90 минут PCM. Версия пакета 0.1.22. Тег не ставится.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| GLO-07 | Файл глоссария на `Документы Jazz`: битый json, битый toml, пустой файл, `{}`, байты не в UTF-8 | Исключения нет. Встроенное «салют джаз» → «СалютДжаз» остаётся | CI |
| KICK-01 | Участник вошёл, затем событие `kicked`, затем снова вошёл | После kick есть `left_at`. Повторный вход: `rejoin_count` 1, `left_at` пустой. Страница слушает `kicked`. Если id ещё неизвестен, событие дописывается после появления локального участника | CI |
| LNG-04 | Соло, 90 окон, затем 300 сообщений чата и одно длиннее лимита, kick и повторный вход, ещё одна реплика | Первая реплика «решили начать доклад», последняя «решили закончить доклад», минута 90 на месте. В чате нет `ХВОСТ`, есть `…` и все 300 коротких | CI |
| EXP-02 | Протокол этого соло в md, html, json | Оба решения в протоколе. Имя `Ёлкин & <b>` в md и json как есть. В html оно `Ёлкин &amp; &lt;b&gt;`, сырой `<b>` в html нет | CI |
| PTH-02 | Имя папки `.\x08`, `.`, `...`, `Анна...`, `CON...` | Не `.` и не `Анна-`. `Анна...` → `Анна`, `CON...` → `meeting`. Повторная очистка не меняет результат | CI |

## 22. Круг 12 — длинное имя, язык, две Анны, нулевое аудио, повторный selftest

Автотест: `tests/test_morning_gap_round12.py`. Пакет остаётся 0.1.22. Тег не ставится.

| ID | Шаги | Ожидание | Где |
|----|------|----------|-----|
| NAM-02 | Имя папки из 119 «А» и `.хвост`, «Ёлка » много раз, 119 «В» и `-ещё` | Не длиннее 120. Не заканчивается на точку, пробел или дефис. Повторная очистка не меняет строку | CI |
| LNG-05 | Анна входит с `language=ru`, говорит, затем `participant_updated` с `language=en` и говорит снова | Первая реплика с русского движка, вторая с английского. Вторая не схлопывается с первой | CI |
| NAM-03 | Два id, оба с именем «Анна», у каждого своё «решили» | В roster две записи. В протоколе оба решения | CI |
| AUD-01 | Пустой PCM-кадр и файл wav из 0 байт, затем нормальный кадр | Встреча не падает. Длительность нулевого файла 0. В транскрипте только реплика после пустого кадра | CI |
| STL-07 | `selftest` offline `--perfect-hyp` два раза в `Документы Jazz/selftest подряд` | Оба раза код 0. Отчёт на месте, секрета нет | CI |

## 23. Что утром только на живой конференции

Не закрывать ночным CI:

1. STL-03 / STL-05 — dual-join selftest с ключом Studio.
2. ASR-07 / ASR-08 — реальная русская речь, auto→GigaAM и явный Whisper.
3. WAV-06 — тот же zip, в PATH нет ffmpeg/sox, реплика в транскрипте.
4. CHT-10 — `/scribe pause|status|resume` видны людям в чате комнаты, имя в roster меняется.
5. PRT-05 — Ctrl+C пишет протокол в новую сессию, `meetings\LATEST` верный.
6. NET-03 и LNG-02 — обрыв сети и встреча длиннее получаса.
7. WIN-01…WIN-05 — глазами на машине заказчика, когда кандидат 0.1.23 собран. Тег не ставить из этого прогона.

Секреты комнаты и SDK-ключ в чат, issue и отчёт не копировать.
