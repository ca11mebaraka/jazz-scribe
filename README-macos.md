# jazz-scribe на macOS (Apple Silicon) — zip + shell

Портативный MVP **без** `.app`, подписи, notarization и автообновления.  
Аналог Windows portable (`jazz-scribe.cmd`): одна папка + `./jazz-scribe.sh`.

Целевая машина приёмки: **MacBook Air M3**. Архитектура артефакта: **arm64**.

## Python только из zip (PBS)

Внутри zip лежит **вендоренный** [python-build-standalone](https://github.com/astral-sh/python-build-standalone) **3.11.x** в `runtime/python/` (точный пин и sha256: `packaging/macos-python-build-standalone.pin`).

Лаунчер `./jazz-scribe.sh` запускает **только** `runtime/python/bin/python3`.

**Запрещено** для продукта:

- системный `/usr/bin/python3`;
- Python из Homebrew (`brew install python`);
- `pip install` / `pip install -U` внутрь уже распакованной установки.

### Почему не brew

1. В brew нет нашего ASR-стека (torch / GigaAM) как воспроизводимого продукта.  
2. PEP 668: brew/system Python часто «externally managed» — произвольный `pip install` ломается или требует опасных флагов.  
3. `brew upgrade` сдвигает версии и ломает пины freeze / RTF.  
4. Portable-контракт = relocatable `runtime/python` внутри zip.

## Распаковка

1. Скачайте `jazz-scribe-<версия>-macos-arm64.zip`.
2. Распакуйте в каталог пользователя, например `~/Apps/jazz-scribe-macos/`.
3. В Терминале:

```bash
cd ~/Apps/jazz-scribe-macos/
chmod +x ./jazz-scribe.sh
```

Не кладите сборку туда, куда нет прав записи без пароля администратора.

## Первый запуск и Gatekeeper (quarantine)

Архив с интернета часто помечается карантином. Выберите **один** способ:

**A. Через Finder (без Терминала):**  
ПКМ (или Control+клик) по `jazz-scribe.sh` → **Открыть** → подтвердите запуск. Повторите при необходимости для вложенных бинарников при первом live.

**B. Снять quarantine со всей папки:**

```bash
xattr -dr com.apple.quarantine ~/Apps/jazz-scribe-macos/
```

После этого:

```bash
cd ~/Apps/jazz-scribe-macos/
./jazz-scribe.sh --self-check
```

Ожидайте строки про `asr-whisper` и `asr-gigaam`.

## `JAZZ_SCRIBE_HOME`

Лаунчер по умолчанию ставит `JAZZ_SCRIBE_HOME` на каталог распаковки (рядом с `jazz-scribe.sh`).  
Туда же смотрят `models/`, `meetings/`, `logs/`, `.env`, если не задали переменную иначе.

Отдельный каталог данных (рекомендуется, чтобы обновление zip не затронуло записи):

```bash
export JAZZ_SCRIBE_HOME="$HOME/Library/Application Support/jazz-scribe"
mkdir -p "$JAZZ_SCRIBE_HOME"
# .env и модели можно держать в этом каталоге; лаунчер всё равно запускайте из папки zip
```

Если `JAZZ_SCRIBE_HOME` указывает **внутрь** папки zip, при обновлении «поверх» не затирайте `models/`, `meetings/`, `logs/`, `.env`.

## Секреты

Скопируйте `.env.example` → `.env` рядом с лаунчером **или** в `JAZZ_SCRIBE_HOME`.  
Задайте `JAZZ_SDK_KEY` (и URL комнаты при необходимости). **Не** вставляйте ключ в чат, issues или скриншоты.

## Типовые команды (как на Windows)

```bash
./jazz-scribe.sh --self-check
./jazz-scribe.sh doctor --no-network
./jazz-scribe.sh preflight --no-network --asr auto --asr-profile balanced
./jazz-scribe.sh --fetch-models --profile balanced
./jazz-scribe.sh selftest --mode offline --perfect-hyp --corpus smoke_ru --asr mock
./jazz-scribe.sh selftest --mode offline --asr auto --asr-profile balanced --corpus smoke_ru
./jazz-scribe.sh selftest --mode offline --asr auto --mp3-dir /path/to/mp3s
./jazz-scribe.sh live --asr auto --asr-profile balanced
./jazz-scribe.sh glossary --help
```

Полные таблицы флагов: `docs/cli-options-ru.md`, машинночитаемо — `docs/cli-options.yaml`.

## Как обновляться (только новый zip)

Автообновления **нет**. **Не** делайте `pip install` в папку установки.

1. Скачайте новый `jazz-scribe-*-macos-arm64.zip`.
2. Распакуйте **поверх** или в соседнюю папку (runtime обновится целиком).
3. **Не удаляйте** каталог данных (`JAZZ_SCRIBE_HOME` / `models` / `meetings` / `logs` / `.env`).
4. Снова `chmod +x ./jazz-scribe.sh` и при необходимости снимите quarantine.
5. `./jazz-scribe.sh --self-check`.

## Сборка из исходников (для разработчика)

На Mac arm64, без sudo/brew:

```bash
./scripts/package-macos.sh
# → dist/jazz-scribe-<ver>-macos-arm64.zip
```

Пины: `packaging/macos-python-build-standalone.pin`, `requirements/macos-constraints.txt`, `requirements/macos-freeze.txt`.  
Обоснование: `docs/design/macos-mvp-packaging-ru.md`.  
Приёмка: `docs/runbook/macos-acceptance-ru.md`.
