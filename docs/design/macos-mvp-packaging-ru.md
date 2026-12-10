# Design note: macOS MVP — zip + shell (задача #23 B/C/D)

Дата: 2026-12-10 (Europe/Moscow).  
Статус: **accepted for implementation** (решения владельца зафиксированы; этот документ — обоснование формата сборки до кода).  
База: `docs/design/macos-feasibility-ru.md` (go с ограничениями).  
Связь: SAV-126 / #23 части B, C, D.

## Зафиксированные решения владельца (не обсуждаются)

| Решение | Значение |
|---------|----------|
| Приёмка | MacBook Air M3 24 ГБ |
| Формат | **zip + shell-лаунчер** `jazz-scribe.sh` (аналог Windows portable) |
| Не в MVP | `.app`, подпись, notarization, Apple Developer, автообновление |
| Первый запуск | ПКМ → Открыть **или** `xattr -dr com.apple.quarantine` |
| Паритет | функции и модели с Windows (GigaAM `v2_rnnt` + faster-whisper-профили, selftest/`--mp3-dir`, глоссарий, live) |
| Движок | **не меняем** |
| Обновление | новый zip поверх; данные в `JAZZ_SCRIBE_HOME` не трогаем |
| Каналы | **без** logic-канала и fingerprint-гейта |
| Параллельная работа | `live.py`, `paths.py`, bridge, `ci.yml` — **не трогать** в этом PR |

## Выбор формата packager: shell vs Python

### Варианты

| Вариант | Плюсы | Минусы |
|---------|-------|--------|
| **A. `scripts/package-macos.sh` (bash)** | Нативный для macOS runner; зеркало «платформенный скрипт» как `package-windows.ps1`; легко `bash -n` / shellcheck на Linux CI; без лишнего host-Python | Длинный bash; осторожность с кавычками |
| B. `scripts/package-macos.py` | Удобнее сложная логика/тесты | Курица-яйцо (packager на host Python, продукт — vendored PBS); меньше паритета с Windows-подходом |
| C. Гибрид (py + thin sh) | Гибкость | Два входа, выше риск рассинхрона |

### Рекомендация (принята)

**A — `scripts/package-macos.sh`.**

Обоснование:

1. Сборка ставит **darwin-arm64** Python/Node и pip-колёса **на macOS**; язык runner’а — bash/zsh.
2. Критерий «без sudo и без brew» закрывается скачиванием **python-build-standalone** (`install_only`, `aarch64-apple-darwin`) и официального Node tarball — shell достаточен.
3. Статические проверки на Linux CI (`bash -n`, shellcheck если есть, pytest по составу текста/контракту лаунчера) не требуют Apple Silicon.
4. Полный zip **не** собирается на Linux: bundled Darwin-Python нельзя выполнить на Linux для `pip install`. Сборка zip = **macOS runner** (открытый вопрос владельцу; в этот PR `ci.yml` не добавляем).

## Раскладка артефакта

```text
jazz-scribe-<ver>-macos-arm64.zip
  jazz-scribe.sh          # set -euo pipefail; JAZZ_SCRIBE_HOME; runtime/{python,node,browser}
  VERSION
  README.txt              # краткий старт (из packaging/README-macos.txt)
  LICENSE, .env.example
  runtime/python/         # python-build-standalone → bin/python3
  runtime/node/           # Node darwin-arm64 (bin/node)
  runtime/browser/        # Playwright Chromium (PLAYWRIGHT_BROWSERS_PATH)
  bridge/                 # npm ci + build:browser + prune
  models/manifest.json
  meetings/  logs/
  docs/runbook/           # в т.ч. macos-acceptance-ru.md
```

Контракт с кодом (правки путей — у параллельного исполнителя): лаунчер выставляет `JAZZ_SCRIBE_HOME`, `PATH` к `runtime/python/bin`, `runtime/node`, `runtime/node/bin`, и ожидает Chromium под `runtime/browser`.

## Python runtime

- Источник: **python-build-standalone** `cpython-3.12.x+YYYYMMDD-aarch64-apple-darwin-install_only.tar.gz` (GitHub Releases astral-sh).
- Почему не системный Python / brew: критерий без sudo/brew; воспроизводимая версия в zip.
- Почему не embeddable CPython как на Windows: у CPython нет официального macOS embeddable zip того же класса; PBS `install_only` — принятый portable-префикс.

## Node / Chromium

- Node: `https://nodejs.org/dist/v<ver>/node-v<ver>-darwin-arm64.tar.gz` (тот же major, что Windows portable, по умолчанию 22.23.5).
- Chromium: `playwright-core` CLI `install chromium` с `PLAYWRIGHT_BROWSERS_PATH=<layout>/runtime/browser`.
- Флаг `--skip-browser` для ускоренных сборок (как Windows `-SkipBrowser`).

## ASR pins (часть C)

Отдельный файл `requirements/macos-constraints.txt` (Windows-файлы не меняем):

- `torch==2.5.1`, `torchaudio==2.5.1` — **обычные** колёса PyPI `macosx_11_0_arm64` (**не** `+cpu` index).
- `onnxruntime==1.17.3` — `macosx_11_0_universal2`.
- `av==19.0.2` — `macosx_14_0_arm64` (PyAV для `--mp3-dir`).
- Транзитивы Whisper/GigaAM — те же версии, что в Windows freeze, где применимо; без Windows-only пакетов (`pyreadline3` и т.п.).

Packager: `pip install` jazz-scribe + extras с `-c requirements/macos-constraints.txt`; torch/torchaudio ставятся с PyPI (не pytorch.org/cpu).

## Лаунчер CLI (паритет Windows)

Те же команды через `./jazz-scribe.sh …` / aliases:

- `selftest` (в т.ч. `--mp3-dir`), `live`, `fetch-models` / `--fetch-models`, `self-check` / `--self-check`, `doctor`, `preflight`, `glossary`, …

## Документация

| Файл | Назначение |
|------|------------|
| `README-macos.md` | Распаковка, quarantine, `JAZZ_SCRIBE_HOME`, обновление zip |
| `docs/runbook/macos-acceptance-ru.md` | Пошаговая приёмка на M3 для не-разработчика |
| `packaging/README-macos.txt` | Краткий README внутри zip |

## Тесты (Linux CI)

`tests/test_macos_packaging_static.py`:

- наличие скриптов/лаунчера/constraints/README;
- `set -euo pipefail`, кавычки/`JAZZ_SCRIBE_HOME`/`runtime/{python,node,browser}` в лаунчере;
- CLI aliases как в `jazz-scribe.cmd`;
- pins в `macos-constraints.txt`;
- `bash -n` на скриптах; shellcheck **если** бинарь есть (иначе skip, не fail).

Не требуют macOS runner и не правят `ci.yml`.

## Что этот PR сознательно не делает

- Не трогает версию, CHANGELOG, release-notes, `[project.scripts]`, `runtime_fingerprint.*`, Windows packager/updater/requirements Windows, `ci.yml`.
- Не создаёт релиз/тег/GitHub Release.
- Не мержит PR; issue закрывает исполнитель при мерже.
- Не проверяет RTF/live на реальном Mac (ждёт владельца).
