# Design note: macOS MVP, часть A — darwin-пути и CI `macos-15`

Дата: 2026-12-10 (Europe/Moscow).  
Статус: design (короткий) → реализация в том же PR.  
Связь: задача #23 / SAV-125; feasibility `docs/design/macos-feasibility-ru.md`.  
Вне объёма: упаковка (`package-macos.sh`, requirements macOS, ранбук — другой исполнитель); Windows-конвейер; версия/CHANGELOG/fingerprint; live-smoke на железе владельца.

## Решения владельца (зафиксированы)

- Распространение: zip + shell-лаунчер; без `.app`, подписи, notarization, автообновления.
- Движок ASR и модели не меняем.
- Приёмка live — отдельно на MacBook Air M3 24 ГБ (не часть A).

## Подход (рекомендация)

Минимальные правки execution-path: платформенные имена бинарей и home, платформенные RU-подсказки, новый CI job. Без рефакторинга portable Windows и без дублирования логики упаковки.

| Область | Изменение | Не меняем |
|---------|-----------|-----------|
| `paths.resolve_app_home` | После `JAZZ_SCRIBE_HOME`: на `darwin` → `~/Library/Application Support/jazz-scribe` | Порядок Windows (`LOCALAPPDATA`) и Linux (`XDG` / `~/.local/share`) |
| `live.resolve_live_paths` | Portable node: `node.exe` только на `win32`, иначе `node`; fallback `PATH` | Семантика `LivePaths`, bundle-пути |
| Chromium marker | Как dual_join: `chrome.exe` / `chrome` / `chromium` (+ macOS `Chromium` при необходимости) | Каталог `runtime/browser`, Playwright install |
| RU-ошибки live/Chromium | На darwin/linux — POSIX-команды, без `.cmd` / PowerShell / `set` | Тексты на Windows |
| `browser_launch.mjs` | Проверка: флаги Chromium кроссплатформенны | Правки только если найдётся реальный macOS-блокер |
| dual_join / self_check hints | Подсказки node/chromium без win-only путей вне `win32` | Логика resolve_node / esbuild (уже знает darwin-arm64) |
| CI | Новый job `macos-15` (arm64): `pip` + unit pytest + bridge npm test | Существующие jobs; live; portable zip |

## Альтернативы (отклонены)

1. Унифицировать `self_check.resolve_app_home` (cwd) и `paths.resolve_app_home` — вне scope; live/portable по-прежнему cwd через self_check.
2. Менять `LOCALAPPDATA`-ветку под «не darwin» — риск регрессии Windows-тестов; darwin вставляем отдельной веткой.
3. Ставить полный ASR freeze в macos CI — тяжело и не нужно для unit/bridge; достаточно `requirements/ci.txt` + `-e ".[dev]"`.

## Тесты

- Darwin-ветки через `monkeypatch` `sys.platform` / `platform.system` — зелёные на Linux CI.
- Существующие tests `resolve_app_home` (LOCALAPPDATA / XDG / env) остаются зелёными.
- CI evidence: фрагмент лога unit-тестов с `macos-15` runner в описании PR.
- После rebase на tip с RSS schema-2 (#213): на darwin `sample_rss_tree` при `JAZZ_RSS_TREE=0` отдаёт probe `self_only_disabled` (не голый `self_only`), иначе `Test macOS` падает на `test_rss_tree_schema2`.

## Не проверено в части A (явно)

- Live join / PCM на реальном Mac.
- Запуск Playwright Chromium на Mac владельца.
- RTF ASR на M3.
- Shell-лаунчер и zip-упаковка (другой PR).
