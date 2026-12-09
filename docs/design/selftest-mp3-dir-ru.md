# Дизайн: самотест на своих MP3 (#15 / SAV-120)

Дата: 2026-12-09 (Europe/Moscow)  
Статус: **design → implement**  
Репозиторий: `ca11mebaraka/jazz-scribe` (пакет **v0.1.31**, база `origin/main` @ `4865d0c`)  
Ветка: `cursor/selftest-mp3-dir-172d`  
Заказчик: указать в `.env` / CLI папку с аудио; «Спикер (самотест)» читает, «Протоколист» пишет протокол; без корпуса/TTS.

## 1. Цель

1. Полный тракт на **своих** записях (MP3/WAV/…) без корпуса и TTS.
2. Offline на Linux проверяем дешёво; live — через уже готовый path C playlist + Chromium `decodeAudioData`.
3. Отчёт: файлы, длительности, текст, RTF; **без выдуманных WER/CER** (поля не заполнять, не ставить 0).
4. Не трогать версию, CHANGELOG, release-notes, `[project.scripts]`, `RUNTIME_FINGERPRINT*`.

## 2. Как устроено сейчас (проверено по коду)

| Слой | Факт |
|------|------|
| Роли | `SPEAKER_DISPLAY_NAME` / `SCRIBE_DISPLAY_NAME` в `selftest/roles.py` |
| Live | `run_live_selftest`: корпус → TTS WAV → `playlist_audio` → `run_dual_join` → `hypotheses_from_capture` (нарезка по **тексту** корпуса) |
| Bridge | `createPlaylistStream`: `fetch` → `decodeAudioData` (MP3 нативно в Chromium) |
| Env fixtures | `JAZZ_SELFTEST_FIXTURES` в `corpus.default_fixtures_dir()` |
| Длительность | `estimate_playlist_ms` / `wav_duration_seconds` — **только WAV** |
| Offline | корпус + эталон; `transcribe_utterance_wav` читает PCM16 WAV |
| Room URL | `selftest --mode live` уже зовёт `resolve_and_apply_room_url` (#11) |

**Вывод:** транспорт плейлиста готов; не хватает источника «папка», оценки длительности non-WAV, режима без эталона и нарезки гипотез по файлам.

## 3. Варианты

### 3.1. Источник аудио

| | Суть | Плюсы | Минусы |
|---|------|-------|--------|
| A | Только CLI `--mp3-dir` | Явно | Нет постоянного .env |
| B | Только env | Удобно | Сложнее переопределить разово |
| **C** | CLI > env > корпус | Как `--fixtures-dir` / fixtures env | Чуть больше кода |

**Выбор: C.** Имя env: `JAZZ_SELFTEST_MP3_DIR` (в `.env.example` только комментарий).

### 3.2. Длительность / таймаут (без новых пакетов)

`mutagen` / `tinytag` в зависимостях **нет**; новая зависимость сдвинет `RUNTIME_FINGERPRINT` → запрещено.

| | Суть | Плюсы | Минусы |
|---|------|-------|--------|
| A | Новая библиотека | Точность | Ломает fingerprint |
| B | Только ffmpeg probe | Точно при наличии | Не на всех Windows portable |
| **C** | Pure Python: WAV header; MP3 Xing/Info/VBRI + CBR fallback; FLAC STREAMINFO; иначе upper-bound по размеру | Без deps; таймаут не «наугад» | VBR без Xing чуть грубее |
| D | Длительность после decode в Node | Точно для live | Offline/таймаут до join всё равно нужны |

**Выбор: C для длительности** (+ опц. ffprobe). Для **декода в WAV под ASR**: PyAV (уже в portable freeze) → ffmpeg PATH → RU-ошибка.  
Таймаут live: `live_timeout_s(playlist_ms)` как сейчас; `playlist_ms` из оценённых длительностей + паузы + prime. Upper-bound при неизвестном кодеке: `size_bytes * 8 / 32000` (32 kbps floor) → не обрываем длинные файлы.

### 3.3. Нарезка ASR / эталон

| | Суть | Рекомендация |
|---|------|----------------|
| Offline | ASR **каждого** файла (WAV напрямую; non-WAV → mono/16k PCM16 через **PyAV** `av`, затем ffmpeg PATH как fallback; иначе RU-ошибка в строке отчёта) | Да |
| Live | Dual-join плейлист для транспорта; строки отчёта — ASR **каждого исходного** файла; ошибка декода → `error`/`note` + `failed_checks`; `full_asr_text` — remote WAV | Да |
| Sidecar | Рядом `1.mp3` → `1.txt`: опциональный эталон и WER/CER только для этого файла | **Включено** (дёшево) |

Декод (portable 0.1.31+ уже имеет `av==19.0.2`): **PyAV → ffmpeg → понятная ошибка**. Новых пакетов/DLL нет; `import av` ленивый.

## 4. Поведение

### 4.1. Разрешение папки

1. `--mp3-dir PATH` (CLI) → побеждает.
2. Иначе `JAZZ_SELFTEST_MP3_DIR` из env / `.env`.
3. Иначе — корпусный путь (как сейчас).

Относительный путь: от `JAZZ_SCRIBE_HOME` (resolve_app_home). Абсолютный — как есть.  
Безопасность: после `resolve()` список файлов только **прямые** дети каталога (`file.resolve().parent == dir.resolve()`); симлинки наружу отбрасываются. Ошибки без стека (exit 2 + отчёт / stderr RU):

- папки нет → «Папка самотеста не найдена: {path}»
- папка есть, аудио нет → «Папка самотеста пуста: {path}»

### 4.2. Плейлист

- Расширения (case-insensitive): `.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.opus` (`.mp3` обязателен в наборе; остальные — да).
- Порядок: **natural sort** по имени (`2.mp3` перед `10.mp3`), ordinal, не locale.
- `speaker` / display: `SPEAKER_DISPLAY_NAME`.
- Live: копирование в `out_dir/playlist_audio` с исходным расширением; prime silence как сейчас.

### 4.3. Режим без эталона

- `corpus` в отчёте: id вида `mp3_dir` (или имя папки), не smoke_ru.
- Метрики `wer` / `cer` / `attribution_accuracy`: **omit / null**, не 0.
- Utterance rows: `file`, `duration_s`, `hyp_text`; `wer`/`cer` только если есть sidecar `.txt`.
- Общие: `audio_seconds`, processing time, `rtf = processing/audio`.
- Пороги WER/CER корпуса **не** применять; pass при успешном ASR ≥1 файла с непустым текстом (и без infra fail). Live: сохранить audio gates (rms / dual-join ok) без WER.

### 4.4. CLI / docs

- `selftest --mp3-dir` по образцу `--fixtures-dir`.
- `docs/cli-options.yaml` + regen `cli-options-ru/en.md`; drift test.
- Runbook / `cli-reference-ru.md`: сценарий doctor + `selftest --mode live --mp3-dir …`.
- `selftest --mode offline` без `--mp3-dir` и без env — **бит-в-бит** корпусный путь.
- `--room-url` / ask URL для live **не ломать**.

### 4.5. PowerShell

Новый код — Python. Если правятся `.ps1` / `.cmd` — только PS 5.1 без `??` и тернарников; в этой задаче ожидаемо не требуется.

## 5. Модули

| Файл | Роль |
|------|------|
| `selftest/mp3_dir.py` | resolve, scan, natural sort, duration, RU errors, sidecar refs |
| `selftest/live.py` | ветка mp3_dir: playlist + timeout + hypotheses_from_mp3_capture |
| `selftest/offline.py` | ветка mp3_dir: per-file ASR + отчёт |
| `selftest/report.py` | md: файлы/RTF; null WER без нулей |
| `cli.py` | `--mp3-dir` |
| tests | natural order 1/2/10; empty/missing; env unset→corpus; duration ±5%; offline e2e |

## 6. Приёмка (доказательства)

1. Плейлист 1/2/10 + негативы + env unset.
2. Длительность известного WAV (и MP3 если сгенерирован ffmpeg только для фикстуры) ≤5% ошибка.
3. Offline `--mp3-dir` на Linux → отчёт с текстом (или честно: нет модели / мок).
4. Live при наличии `JAZZ_SDK_KEY`; иначе прямо «live не проверен».
5. Зелёный CI (PS 5.1 + Package smoke); флак `test_three_hour_extractive_perf_budget` — рестарт.
6. `RUNTIME_FINGERPRINT` не менять. **Не мержить.**
