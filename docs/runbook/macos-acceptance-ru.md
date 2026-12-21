# Ранбук приёмки macOS MVP (MacBook Air M3)

Для человека **без** опыта разработки. Цель: проверить zip + `jazz-scribe.sh` на **MacBook Air M3 (24 ГБ)** и прислать владельцу короткий пакет результатов.

Версия пакета смотрите в файле `VERSION` внутри распакованной папки.  
Секреты (`JAZZ_SDK_KEY` и пароли комнат) — **только** в `.env` / переменных окружения. **Не** вставляйте ключ в чат, почту, скриншоты терминала с `echo`/`printenv`.

Python в продукте — **только** вендоренный `runtime/python/bin/python3` (python-build-standalone 3.11.x).  
**Не** ставьте зависимости через Homebrew и **не** выполняйте `pip install` в распакованную папку: обновление = новый zip.  
Почему не brew: нет нашего torch/GigaAM-канала, PEP 668 ломает произвольный pip, `brew upgrade` сбивает пины.

Сверка команд: `./jazz-scribe.sh --help`, `./jazz-scribe.sh selftest -h`, `./jazz-scribe.sh preflight -h`, `./jazz-scribe.sh live -h`, `docs/cli-options.yaml`.  
План клиентской приёмки (схема `acceptance-report.json`): [`docs/verification/client-acceptance-macos-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/verification/client-acceptance-macos-ru.md).

---

## Быстрый чек-лист живой приёмки (M3, без admin / brew)

Только **синтетика** (`smoke_ru` / mock). Реальные записи и транскрипты встреч **запрещены**.

### A. Откуда взять артефакт

| Что | Где |
|-----|-----|
| Готовый zip для владельца | Сборка на M3 из ветки `macos/mvp-combined` ([PR #211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) — **не мержить**): см. §«Сборка zip» ниже |
| CI evidence (не полный zip) | Job **`macOS ASR runtime (PBS 3.11)`** на [PR #208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) → artifact **`macos-asr-runtime-evidence`** (`pip-check`, `import-smoke`, freeze) |
| Упаковка (#208) | Ветка `cursor/macos-mvp-packaging-bcd-e3bc` |

### B. Сборка zip на MacBook (без sudo / brew)

```bash
# Исходники combined (или #208, если paths из #209 ещё не нужны):
curl -L "https://codeload.github.com/ca11mebaraka/jazz-scribe/zip/refs/heads/macos/mvp-combined" -o mvp.zip
unzip mvp.zip && cd jazz-scribe-macos-mvp-combined

chmod +x scripts/package-macos.sh jazz-scribe.sh
./scripts/package-macos.sh
# Layout: dist/jazz-scribe-macos/
# Zip:    dist/jazz-scribe-<версия>-macos-arm64.zip
```

Распакуйте zip, например в `~/Apps/jazz-scribe-macos/` (не в системные каталоги).

### C. Smoke на распакованном zip (5–10 мин)

```bash
cd ~/Apps/jazz-scribe-macos/
chmod +x ./jazz-scribe.sh
xattr -dr com.apple.quarantine .
./jazz-scribe.sh --self-check
./jazz-scribe.sh selftest --mode offline --perfect-hyp --corpus smoke_ru --asr mock
```

С моделями (сеть, один раз):

```bash
./jazz-scribe.sh fetch-models --profile balanced
./jazz-scribe.sh selftest --mode offline --asr auto --asr-profile balanced --corpus smoke_ru
./jazz-scribe.sh preflight --no-network --asr auto --asr-profile balanced
# пришлите строку rtf=… и VERSION; секреты не копируйте
```

Live (опционально, SDK key только в `.env`): шаги §4 ниже.  
Полная таблица «что прислать» — §5.

---

## 0. Что должно лежать на столе

- Распакованный `jazz-scribe-*-macos-arm64.zip` (или инструкция, откуда взять zip).
- Доступ в интернет для первого `fetch-models` и live (для offline mock-selftest сеть не обязательна).
- По желанию: папка с тестовыми `.mp3` / `.wav` для `--mp3-dir`.
- SDK key уже есть у владельца — попросите выдать его **вне чата** (файл `.env` или менеджер секретов).

---

## 1. Распаковка, quarantine, первый запуск

1. Распакуйте zip, например в `~/Apps/jazz-scribe-macos/`.
2. Откройте **Терминал** (Программы → Утилиты → Терминал).
3. Выполните по очереди (путь поправьте, если папка другая):

```bash
cd ~/Apps/jazz-scribe-macos/
chmod +x ./jazz-scribe.sh
xattr -dr com.apple.quarantine .
./jazz-scribe.sh --self-check
```

Альтернатива без `xattr`: в Finder ПКМ по `jazz-scribe.sh` → **Открыть** → подтвердить.

4. **Нормально:** команда завершается без красного FAIL; в выводе есть упоминания ASR (whisper / gigaam в зависимости от сборки).
5. **Ненормально:** «повреждено и не может быть открыто» после снятия quarantine; отсутствие `runtime/python` / `runtime/node`; код выхода ≠ 0 у `--self-check` на чистой распаковке.

Скопируйте в отчёт владельцу: полный вывод `--self-check` и содержимое файла `VERSION`.

Опционально задайте отдельный дом данных (чтобы потом обновлять zip спокойнее):

```bash
export JAZZ_SCRIBE_HOME="$HOME/Library/Application Support/jazz-scribe"
mkdir -p "$JAZZ_SCRIBE_HOME"
```

Если задали `JAZZ_SCRIBE_HOME` снаружи zip — положите туда `.env` и при необходимости перенесите `models/`.

---

## 2. Offline selftest (встроенный корпус + опционально MP3)

### 2.1. Быстрый scorer без моделей (smoke)

```bash
cd ~/Apps/jazz-scribe-macos/
./jazz-scribe.sh selftest --mode offline --perfect-hyp --corpus smoke_ru --asr mock
```

- **Нормально:** отчёт создан, команда завершилась успешно (мок без настоящей ASR).
- **Ненормально:** падение с traceback про отсутствующий лаунчер/Python; пустой каталог без `jazz-scribe.sh`.

### 2.2. Offline с реальной ASR (нужны веса)

Сначала модели (один раз, качает в `models/` под app home):

```bash
./jazz-scribe.sh --fetch-models --profile balanced
# то же самое:
./jazz-scribe.sh fetch-models --profile balanced
```

Затем корпус:

```bash
./jazz-scribe.sh selftest --mode offline --asr auto --asr-profile balanced --corpus smoke_ru
```

- Смотрите каталог отчёта (по умолчанию рядом с запуском / в указанном `--out-dir`): файл вроде `selftest-report.md` / JSON.
- **Нормально:** есть гипотезы ASR; для GigaAM в метаданных/отчёте ожидается профиль с `v2_rnnt` при `auto`+`balanced`, если GigaAM установлен.
- **Ненормально:** сразу FAIL «нет движка» после успешного `fetch-models`; зависание без прогресса десятки минут на коротком `smoke_ru` (пришлите хвост терминала).

### 2.3. Опционально: свои MP3

```bash
./jazz-scribe.sh selftest --mode offline --asr auto --asr-profile balanced --mp3-dir "/path/to/my mp3s"
```

- Нужен реальный `--asr` (**не** `mock`).
- Декод non-WAV идёт через **PyAV** (`av` в portable); системный `ffmpeg` не обязателен.
- WER/CER считаются **только** если рядом с аудио лежит sidecar `.txt`; иначе метрики `null` — это **нормально**, не ноль и не ошибка.
- Пустая папка / нет подходящих файлов → ошибка с подсказкой про `--mp3-dir` / `JAZZ_SELFTEST_MP3_DIR` — ожидаемо.

Сохраните путь к отчёту и приложите `selftest-report.md` (без секретов).

---

## 3. RTF probe: куда смотреть, какие числа прислать

Команда:

```bash
./jazz-scribe.sh preflight --no-network --asr auto --asr-profile balanced
```

(После появления моделей; без `--no-network`, если хотите ещё и TLS-проверку до SaluteJazz — URL без отправки ключей: `--url https://…`.)

В конце текста ищите строку вида:

```text
rtf=0.xxx
```

и блок проверки `[asr_probe]` (сообщение с `RTF=…` и именем engine/model).

Также полезны строки `[ram]` / `[cpu]` (доступная RAM, не «секрет»).

| Что прислать | Откуда |
|--------------|--------|
| **RTF** | строка `rtf=…` и/или detail `asr_probe` |
| **RSS / память** | из offline selftest: поле `peak_rss_mb` в JSON/отчёте метрик, если есть; **или** скрин/цифры **Мониторинг системы** → процесс `python` / Chromium во время preflight/selftest (пиковое «Память»); **или** текст check `[ram]` из preflight |
| Предупреждение | если RTF **> 0.7**, preflight даёт **WARN** (это порог продукта) — пришлите как есть |

Не отключайте probe флагом `--no-asr-probe`, иначе RTF не будет.

---

## 4. Live-smoke (при наличии SDK key)

1. Создайте `.env` в app home (рядом с лаунчером или в `JAZZ_SCRIBE_HOME`):

```bash
cp .env.example .env
# Откройте .env в Текстовом редакторе и впишите JAZZ_SDK_KEY=…
# при необходимости JAZZ_ROOM_URL=…
```

2. Короткая проверка до входа:

```bash
./jazz-scribe.sh doctor
./jazz-scribe.sh preflight --asr auto --asr-profile balanced
```

3. Live (короткая встреча / тестовая комната):

```bash
./jazz-scribe.sh live --asr auto --asr-profile balanced --no-ask-url --room-url "https://…"
```

Или без `--room-url`: лаунчер может спросить URL в интерактивном Терминале (если не указан `--no-ask-url`).

4. Поговорите 1–2 минуты → **Ctrl+C**. Ожидайте папку под `meetings/` и `protocol.md` / транскрипт.

5. Альтернатива dual-join selftest:

```bash
./jazz-scribe.sh selftest --mode live --asr auto --asr-profile balanced --corpus smoke_ru --no-ask-url
```

(Нужен `JAZZ_SDK_KEY`; значение ключа в логах **не** должно печататься.)

- **Нормально:** join комнаты, строки в транскрипте, лог bridge под `logs/`.
- **Ненормально:** мгновенный выход без join; постоянный FAIL TLS/ключа (проверьте `.env`, не присылайте сам ключ); Chromium не стартует (проверьте, что в zip был `runtime/browser`, сборка без `--skip-browser`).

---

## 5. Таблица «что прислать владельцу»

| # | Артефакт | Как получить |
|---|----------|--------------|
| 1 | Версия | файл `VERSION`; вывод `./jazz-scribe.sh --version` |
| 2 | `uname` | `uname -a` (должно быть `arm64` / Darwin) |
| 3 | Вывод `--self-check` | шаг 1 |
| 4 | Вывод offline selftest | шаг 2; приложите `selftest-report.md` |
| 5 | RTF | строка `rtf=` из `preflight` |
| 6 | RSS / RAM | `peak_rss_mb` и/или Мониторинг системы / `[ram]` |
| 7 | Live | «успех / неуспех» + **без** ключа: есть ли `meetings/…/transcript` или protocol; код выхода; хвост лога `logs/bridge-*.log` с вымаранными URL `psw=` |
| 8 | Опционально MP3 | команда с `--mp3-dir` и отчёт |

Формат ответа владельцу (можно скопировать):

```text
macOS acceptance
VERSION: …
uname: …
self-check: OK/FAIL
selftest offline: OK/FAIL (путь к отчёту)
preflight rtf=…
rss/peak_rss_mb/ram: …
live: OK/FAIL (без ключей)
замечания: …
```

---

## 6. Пустые MP3 / ошибки: что нормально, что нет

| Ситуация | Оценка |
|----------|--------|
| Пустой `--mp3-dir` или нет аудиофайлов | Ожидаемая ошибка с подсказкой пути — **не баг упаковки** |
| Есть MP3, нет sidecar `.txt` | Транскрипт есть, WER/CER = `null` — **нормально** |
| Нет `av` / не декодируется MP3 и нет `ffmpeg` в PATH | Сбой декода в отчёте — **баг/дыра сборки** (portable должен везти PyAV) |
| Gatekeeper «неизвестно» до ПКМ/`xattr` | **Нормально** для неподписанного zip |
| После `xattr` всё ещё «повреждено» | **Ненормально** — пришлите точный текст диалога macOS |
| `fetch-models` оборвался на сети | Можно повторить; удалите битый каталог модели и повторите — **операционно нормально** |
| WARN RTF > 0.7 на M3 24 ГБ | Зафиксировать цифру; не считать «сломанным zip» без других FAIL |
| Отсутствие автообновления / `.app` | По дизайну MVP — **не дефект** |

---

## 7. Обновление zip (напоминание)

Скачать новый zip → распаковать поверх → **не** трогать `JAZZ_SCRIBE_HOME` / `models` / `meetings` / `logs` / `.env` → снова `chmod +x ./jazz-scribe.sh` и quarantine при необходимости → `--self-check`.

**Запрещено:** `pip install …` / `python3 -m pip install …` в каталог установки (в том числе с brew Python). Так ломаются пины и relocatable runtime.

Подробнее для оператора: [`README-macos.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/README-macos.md).
