# Design note: macOS MVP — zip + shell (задачи #23 B/C/D + #24)

Дата: 2026-12-10 (Europe/Moscow).  
Статус: **accepted for implementation** (решения владельца зафиксированы; этот документ — обоснование до/вместе с кодом).  
База: `docs/design/macos-feasibility-ru.md` (go с ограничениями).  
Связь: SAV-126 / #23 B–D; дополнение #24 (PBS 3.11 pin, freeze, CI).

## Зафиксированные решения владельца (не обсуждаются)

| Решение | Значение |
|---------|----------|
| Приёмка | MacBook Air M3 24 ГБ |
| Формат | **zip + shell-лаунчер** `jazz-scribe.sh` (аналог Windows portable) |
| Не в MVP | `.app`, подпись, notarization, Apple Developer, автообновление |
| Первый запуск | ПКМ → Открыть **или** `xattr -dr com.apple.quarantine` |
| Паритет | функции и модели с Windows (GigaAM `v2_rnnt` + faster-whisper-профили, selftest/`--mp3-dir`, глоссарий, live) |
| Движок | **не меняем** |
| Обновление | **только новый zip** поверх; данные в `JAZZ_SCRIBE_HOME` не трогаем; **`pip install` в живую установку запрещён** |
| Python | **только** вендоренный python-build-standalone **3.11.x** с точным пином + sha256 |
| Каналы | **без** logic-канала и fingerprint-гейта |

## Выбор формата packager: shell vs Python

| Вариант | Плюсы | Минусы |
|---------|-------|--------|
| **A. `scripts/package-macos.sh` (bash)** | Нативный для macOS; зеркало Windows PS1; `bash -n` / shellcheck на Linux | Длинный bash |
| B. Python packager | Удобнее сложная логика | Курица-яйцо vs vendored PBS |
| C. Гибрид | Гибкость | Два входа |

**Принято: A.** PBS bootstrap вынесен в `scripts/bootstrap-macos-pbs.sh` (sha256), packager и CI его переиспользуют.

## Python runtime (#24)

Пин в репозитории: `packaging/macos-python-build-standalone.pin`

| Поле | Значение (текущий пин) |
|------|-------------------------|
| tag | `20261208` |
| version | `3.11.18` |
| archive | `cpython-3.11.18+20261208-aarch64-apple-darwin-install_only.tar.gz` |
| sha256 | `0c43a8db2032961456bce4daf81173ac4fd00d315839a3b71c588528ab7fe702` (проверен скачиванием на Linux-агенте) |

Правила:

1. `jazz-scribe.sh` запускает **только** `runtime/python/bin/python3`. Нет fallback на `PATH` / brew.
2. `package-macos.sh` не принимает override версии Python с CLI; только pin-файл; при отсутствии вендоренного — RU-ошибка и exit ≠ 0.
3. Системный и Homebrew Python **запрещены** для продукта.

### Почему не brew / не system Python

| Причина | Пояснение |
|---------|-----------|
| Нет torch в brew как продукта | ASR-стек ставится из PyPI с точными пинами; brew не является каналом поставки GigaAM/torch |
| PEP 668 | system/brew Python часто «externally managed» — `pip install` в него ломается или требует `--break-system-packages` |
| `brew upgrade` | плавающие версии ломают воспроизводимость freeze / RTF |
| Portable контракт | zip должен быть relocatable: `runtime/python` внутри архива |

## Зависимости

| Файл | Роль |
|------|------|
| `requirements/macos-constraints.txt` | Жёсткие пины: `torch==2.5.1`, `torchaudio==2.5.1`, `onnxruntime==1.17.3`, `numpy==1.26.4`, … |
| `requirements/macos-freeze.txt` | Полный etalon `pip freeze` (без path-install jazz-scribe) |

Сборка: `pip install -c constraints -r freeze`, затем path-install jazz-scribe с `-c`, затем `pip check` + сравнение freeze.

**av:** Windows etalon `19.0.2` (cp312-abi3). На CPython **3.11** arm64 этого колеса нет; macOS pin = `av==18.1.1` (есть `cp311-abi3-macosx_14_0_arm64`).  
**networkx:** Windows etalon `3.7` требует Python ≥3.12; macOS pin = `3.6.1`.  
Оба — зафиксированные macOS-only расхождения из‑за PBS 3.11.

**Происхождение freeze:** файл составлен на Linux из Windows etalon + PyPI probe; **не** снят `pip freeze` на живом Mac. CI job `macos-asr-runtime` ставит стек на `macos-15`, сверяет freeze и выкладывает артефакт `macos-pip-freeze.txt` — при drift обновить etalon из артефакта.

## Playwright / Chromium

Пин: `packaging/macos-playwright.pin` (`playwright-core==1.65.2` из lockfile, chromium revision `1255`).  
CI и packager падают при расхождении lock ↔ pin ↔ `browsers.json` ↔ установленный каталог Chromium.

## CI

Job **`macOS ASR runtime (PBS 3.11)`** (`macos-asr-runtime`) в **конце** `.github/workflows/ci.yml`, `runs-on: macos-15`.  
Имя/ключ отличны от PR #209 `Test macOS (macos-15)` / `test-macos`, чтобы снизить конфликт merge.  
Live не запускается. Windows jobs не меняются по смыслу.

## Политика обновления

Только новый `jazz-scribe-*-macos-arm64.zip` поверх.  
Запрещено: `pip install` / `pip install -U` в уже распакованную копию (launcher не вызывает pip; docs/runbook явно запрещают; статический тест ищет `pip install` вне packager/bootstrap/CI helper scripts).

## Раскладка артефакта

```text
jazz-scribe-<ver>-macos-arm64.zip
  jazz-scribe.sh
  VERSION, README.txt, LICENSE, .env.example
  runtime/python/          # PBS 3.11.x + site-packages; PYTHON_BUILD_STANDALONE.pin
  runtime/node/
  runtime/browser/         # Chromium + PLAYWRIGHT.pin
  bridge/, models/, meetings/, logs/, docs/runbook/
```

## Что сознательно не делаем

Версия / CHANGELOG / release-notes / `runtime_fingerprint.*` / Windows packager/updater / merge без запроса владельца.
