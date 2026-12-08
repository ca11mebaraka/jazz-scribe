# Памятка оператора: живая конференция (Windows, 5 минут)

Для стрессового утра перед лайвом. Команда входа в комнату — **`live`** (не `join`).  
Обновление portable — скрипт `scripts\update-jazz-scribe.cmd` (не подкоманда CLI).  
Секреты в чат / issue / скриншоты **не копировать**. Значения ключей CLI не печатает.

Полное руководство: [`runbook/user-guide-ru.md`](runbook/user-guide-ru.md).  
Симптомы и длинный список: [`runbook/troubleshooting-ru.md`](runbook/troubleshooting-ru.md).

---

## 0. Чеклист до встречи (вечером / за 30+ минут)

- [ ] Portable zip распакован **не** в `Program Files` (например `%USERPROFILE%\Apps\jazz-scribe\`).
- [ ] Рядом с `jazz-scribe.cmd` есть `.env` (из `.env.example`).
- [ ] В `.env` заданы **без озвучивания вслух / без скринов**:
  - `JAZZ_SDK_KEY`
  - `JAZZ_ROOM_URL` **или** `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD`
  - по желанию `JAZZ_SCRIBE_OPERATORS=ВашеИмяВJazz` (иначе `/scribe` отклонит команды)
- [ ] На старте `live` можно ввести другой invite URL (приглашение с маской `psw=***`); Enter оставляет `.env`. Одноразово: `--room-url "https://…/calls/…?psw=…"`. Скрипты/CI: `--no-ask-url` или pipe без TTY. `.env` CLI не перезаписывает.
- [ ] Ноутбук на питании; сон отключён: `powercfg /change standby-timeout-ac 0`
- [ ] Антивирус не карантинит `runtime\browser` и не блокирует запись в `meetings\` / `logs\`
- [ ] Свободно ≥ **2–3 ГБ** диска и ≥ **4 ГБ** RAM (для `balanced` / GigaAM)
- [ ] Сеть до SaluteJazz есть (VPN/прокси согласованы заранее)
- [ ] Организатор предупредил участников: в комнате будет видимый «Протоколист (запись)»

Быстрая проверка (из каталога zip):

```bat
cd /d "%USERPROFILE%\Apps\jazz-scribe\"
jazz-scribe.cmd doctor --no-network
jazz-scribe.cmd preflight --asr auto --asr-profile balanced
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
```

Ожидание: `doctor`/`preflight` без FAIL; offline selftest `pass=True`.  
Если `preflight` WARN по RTF/RAM — на лайве сразу `--asr-profile fast` или `--asr-low-memory`.

Опционально (если есть свежий релиз и время):

```bat
scripts\update-jazz-scribe.cmd -DryRun
```

---

## 1. Запуск за 5 минут

Из каталога portable (cmd):

```bat
cd /d "%USERPROFILE%\Apps\jazz-scribe\"
jazz-scribe.cmd preflight
jazz-scribe.cmd live
```

Что увидите при нормальном старте:

1. Загрузка `.env` — только **имена** ключей, в скобках `значения скрыты`.
2. Приглашение `URL конференции […?psw=***]:` (Enter = из конфига; или сразу `--room-url` / `--no-ask-url`).
3. Лёгкий preflight (WARN/FAIL); при FAIL `live` не стартует.
4. Строка ASR (`asr=auto` → для RU обычно GigaAM; иначе Whisper).
5. Bridge + Chromium; бот появляется в roster как протоколист.

Во время встречи:

| Действие | Как |
|----------|-----|
| Пауза / статус / продолжить | `/scribe pause` · `status` · `resume` (от имени из `JAZZ_SCRIBE_OPERATORS`) |
| Остановить запись и собрать протокол | **Ctrl+C** в окне `live` |
| Не выключать крышку / сон | иначе оборвётся bridge |

После Ctrl+C:

```bat
jazz-scribe.cmd meetings list
type meetings\LATEST
REM протокол уже должен быть в meetings\<id>\protocol.md
REM пересобрать: jazz-scribe.cmd protocol meetings\<id>
```

`--meeting-id` задавайте только если нужно **дописать** ту же папку после обрыва; иначе `live` сам создаст новую сессию.

---

## 2. Типовые сбои (что делать сразу)

### Нет звука / пустой транскрипт, люди в комнате есть

1. В чате: `/scribe status` — не на паузе ли запись.
2. Откройте `meetings\<id>\events.jsonl` — есть ли `set_pcm_capture` / речь; смотрите `logs\bridge-*.log`.
3. Перезапуск: `live` с **тем же** `--meeting-id` (папка допишется).
4. Если WER «как ускоренная плёнка» — нужен bridge с ресемплом 48→16 кГц (обновите zip).

### Нет ключа / exit 2 при старте

Сообщение про отсутствующие env (`JAZZ_SDK_KEY`, комната, пароль) — **значения не печатаются**.

1. Проверьте `.env` рядом с `jazz-scribe.cmd` (не в другой папке).
2. Перезапустите **то же** окно cmd после правки `.env`.
3. Проверка без комнаты: `jazz-scribe.cmd live --mock --asr mock`.
4. Диагностика: `jazz-scribe.cmd doctor` / `preflight` (секреты только set/missing).

### Упал ASR / «очередь переполнена» / deferred

- Запись WAV обычно **продолжается**; смотрите `events.jsonl` (`asr_error`, `asr_mode_changed`).
- Сразу: `--asr-profile fast` или `--asr-low-memory`; меньше параллельных приложений.
- После встречи: `protocol` по уже сохранённому `transcript.md`.
- Слабый ПК: [`runbook/weak-machine-ru.md`](runbook/weak-machine-ru.md).

### Обрыв сети / bridge упал mid-meeting

1. Не удаляйте `meetings\<id>\` — частичный `transcript.md` уже там.
2. `jazz-scribe.cmd live --meeting-id <тот_же_id>` — допишет реплики.
3. Затем: `jazz-scribe.cmd protocol --meeting-id <id>`.
4. Если stderr содержит `ОШИБКА [port_in_use]` и `address already in use` — порт 8765 занят старым `live`. Закройте его или запустите с `--port 8766`. Код выхода 2, без traceback.

### Пустой / бесполезный протокол

1. Есть ли текст в `transcript.md`? Если нет — сначала чините звук/ASR, не LLM.
2. Пересборка без облака: `jazz-scribe.cmd protocol meetings\<id>` (`--provider none` = extractive).
3. `simulate --protocol none` уже пишет extractive; чтобы **не** писать файл — `--protocol skip`.
4. Облачный/`gigachat` без `--allow-cloud` даст отказ (код 2) — это нормально.

### Не открылся Chromium

1. Исключения антивируса: `runtime\browser`, `meetings\`, `logs\`.
2. Переустановка (из корня zip, **без admin**):

```bat
set PLAYWRIGHT_BROWSERS_PATH=%CD%\runtime\browser
runtime\node\node.exe bridge\node_modules\playwright-core\cli.js install chromium
```

3. Повтор: `jazz-scribe.cmd live`. Смотрите код `chromium_blocked` / `chromium_missing`.

### Кириллица / пробелы в пути

- Держите установку в профиле пользователя, напр. `%USERPROFILE%\Документы Jazz\portable`.
- Не `Program Files`. Права admin не нужны.
- Если «нет записи» — антивирус/ACL; `doctor` / сообщение `path_not_writable`.
- Консоль: запускайте через `jazz-scribe.cmd` (UTF-8); при кракозябрах — `chcp 65001`.

### Обновление portable сломалось

```bat
scripts\update-jazz-scribe.cmd -DryRun
scripts\update-jazz-scribe.cmd -InstallDir "%USERPROFILE%\Apps\jazz-scribe"
```

Что видит оператор (коды те же, текст разный):

| Ситуация | Код | Текст |
|----------|-----|--------|
| Тега нет (например `-Version 0.1.23`, пока релиз не опубликован) | 2 | `Релиз не найден: … Это не обрыв сети.` Повторите без `-Version` или дождитесь тега. Не качайте чужой zip. |
| GitHub/прокси недоступны, обрыв загрузки | 2 | `Сеть/GitHub API:` или `Загрузка zip не удалась` |
| Размер или SHA256 не совпали (битый zip) | 3 | `Размер файла не совпал` / `SHA256 не совпал`. Удалите скачанное и повторите; проверьте прокси. |
| Архив не распаковался | 4 | `Не удалось распаковать архив` |

- Сохраняются: `models\`, `meetings\`, `logs\`, `runtime\browser`, `.env`.
- После обновления: `jazz-scribe.cmd --self-check` (ожидайте `asr-whisper` и `asr-gigaam`).

---

## 3. Диагностика для разработчика (2 минуты, без секретов)

Соберите **архив без `.env`** и без содержимого с паролями:

```bat
jazz-scribe.cmd doctor --json --no-network > logs\doctor-offline.json
jazz-scribe.cmd preflight --json > logs\preflight.json
jazz-scribe.cmd --version
```

В архив / issue положите:

| Что | Зачем |
|-----|--------|
| `logs\doctor-offline.json`, `logs\preflight.json` | окружение, диск, extras (секреты только present/missing) |
| `logs\bridge-<session>.log` | bridge / Chromium / leave |
| `meetings\<id>\run_meta.json` | RTF, lag, `lost_audio_seconds`, RSS |
| хвост `meetings\<id>\events.jsonl` | `asr_error`, reconnect, pause (без ПДн по возможности) |
| версия / commit / имя zip | `jazz-scribe.cmd --version`, имя файла релиза |
| симптом одной фразой + время (Europe/Moscow) | «пустой transcript после unmute», «Chromium не старт»… |

**Не класть:** `.env`, значения ключей, полный `transcript.md` с чужой речью в публичный чат, пароль комнаты, `psw=` из URL.

Полезные команды самопроверки:

```bat
jazz-scribe.cmd self-check
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
REM live-selftest только если есть ключ и 5–10 мин:
jazz-scribe.cmd selftest --mode live --corpus smoke_ru --tts fixture
```

---

## 4. Шпаргалка команд

| Задача | Команда |
|--------|---------|
| Справка | `jazz-scribe.cmd --help` · `… <cmd> --help` |
| Диагностика | `doctor` · `preflight` · `self-check` |
| Вход в комнату | `live` (+ ASR-флаги) |
| Протокол | `protocol meetings\<id>` или `protocol --meeting-id …` |
| Дым без комнаты | `simulate --asr mock` · `live --mock` |
| Selftest | `selftest --mode offline\|live` |
| Обновление zip | `scripts\update-jazz-scribe.cmd` |

Коды выхода: `0` ок · `1` логический FAIL · `2` usage / нет секретов / отказ.  
Ошибки в stderr: `ОШИБКА [code]: …` и строка `→` со следующим шагом.
