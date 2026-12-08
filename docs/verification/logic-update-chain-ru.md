# Приёмка: цепочка logic-обновлений

Дата: 2026-12-08 (Europe/Moscow).  
Ветка: `cursor/logic-update-chain`.  
Design: [`docs/design/logic-update-chain-ru.md`](../design/logic-update-chain-ru.md).  
Выбор: **A** (цепочка в updater), не B (составной пакет).

## Что сделано

- `-AllowChain` / `-Mode logic-chain`, константа `MaxLogicChainSteps = 3`.
- План **до** загрузки zip: онлайн — GitHub Releases API; офлайн — `logic-manifest.json` из нескольких `-LogicZip` / каталога.
- Последовательный apply с gate на каждом шаге; откат к origin через обратный проход `step_backups`; маркер `mode=logic-chain`.
- Pester: `tests/powershell/LogicUpdateChain.Tests.ps1` (5 обязательных + 2 вспомогательных).
- Документы: runbook update/cli/ADR-0016 дополнение, design note.

Не менялись: версия пакета, `CHANGELOG.md`, `docs/release-notes/`, `release.yml`. PR не мержится.

## Среда проверки (честно)

| Проверка | Результат |
|----------|-----------|
| Локально Windows PowerShell **5.1** | **недоступен** на этой VM (Linux) |
| `pwsh` 7.7.0 | установлен и использован |
| Джоба `powershell51-tests` в CI на `main` | **нет** (в `.github/workflows/ci.yml` только `PowerShell script tests (pwsh)`) |
| Реальные logic-zip GitHub | `v0.1.28` / `v0.1.29` скачаны с Releases |
| Full install база | `jazz-scribe-0.1.27-win-x64.zip` (381 MB) с Releases |

## 1) Прогон 0.1.27 → 0.1.29 одной командой (реальные артефакты)

Использованы:

- install: распакованный full `jazz-scribe-0.1.27-win-x64.zip`;
- logic: `jazz-scribe-0.1.28-win-x64-logic.zip`, `jazz-scribe-0.1.29-win-x64-logic.zip` с GitHub Releases.

Команда:

```text
pwsh -NoProfile -File scripts/update-jazz-scribe.ps1 \
  -InstallDir /tmp/jazz-install-027 \
  -Mode logic-chain -Version 0.1.29 \
  -LogicZip '.../0.1.28-win-x64-logic.zip;.../0.1.29-win-x64-logic.zip'
```

Вывод (сокращённо, полный лог `/tmp/accept-chain-ok.log`):

```text
Цепочка logic: 2 шаг(ов), суммарно ~0.8 МБ
  1/2: 0.1.27 -> 0.1.28
  2/2: 0.1.28 -> 0.1.29
...
[info] Шаг цепочки завершён: VERSION=0.1.28
...
[info] Шаг цепочки завершён: VERSION=0.1.29
Готово (канал logic-chain, локальные zip). Установлена версия 0.1.29 -> /tmp/jazz-install-027
EXIT:0
VERSION= '0.1.29'
```

## 2) Провал на середине → VERSION исходная

Синтетический install + zip (тот же updater). Лог `/tmp/accept-midfail.log`:

```text
[info] Шаг цепочки завершён: VERSION=0.1.28
WARNING: Ошибка цепочки logic: ... Откат к 0.1.27…
MIDFAIL_VERSION=0.1.27
MIDFAIL_APP=app-0.1.27
```

## 3) Разрыв 3+ / дырка — отказ без загрузки

```text
GAP_PLAN Ok=False downloads=0
GAP_REASON: Цепочка 0.1.27 -> 0.1.31 требует 4 шагов (лимит 3). Full быстрее и надежнее: -Mode full -Version 0.1.31

HOLE Ok=False downloads=0
HOLE_REASON: Промежуточный релиз 0.1.28 без logic-актива; цепочка 0.1.27 -> 0.1.31 недостижима. Full быстрее и надежнее: -Mode full -Version 0.1.31
```

(`LogicZipDownloadCount=0`.)

## 4) Pester (pwsh 7)

```text
Tests Passed: 46, Failed: 0, Skipped: 0, Inconclusive: 0, NotRun: 0
```

Включая `LogicUpdateChain.Tests.ps1` (7 passed) и прежние LogicUpdate / PackageWindows / UpdateJazzScribe.  
Windows PowerShell 5.1 / отдельная CI-джоба — **не прогонялись** (их нет на main).

## 5) ruff / pytest / docs-version-refs

```text
python3 -m ruff check src tests
All checks passed!

python3 -m pytest -q
1274 passed, 2 skipped, 1 warning

docs-version-refs True (package version mentioned in user-facing docs)
```

CI на PR [#198](https://github.com/ca11mebaraka/jazz-scribe/pull/198) (commit `5d22aa9`): **все 6 checks зелёные** (2026-12-08, Europe/Moscow). Отдельной джобы Windows PowerShell 5.1 по-прежнему нет.

## Безопасность (ревью diff до PR)

- Path traversal / protected paths в `Invoke-LogicUpdate` не ослаблены.
- Backup roots по-прежнему только под InstallDir; имя `.update-backup-yyyyMMdd-HHmmss[-xxxxxxxx]`.
- Цепочечный откат не оставляет mid-VERSION при успехе отката.
- Gate fingerprint/base/sha256 до записи на каждом шаге.
- План отказа по лимиту/дырке не скачивает zip.

## Осталось / блокеры

- CI на PR подтверждён зелёным (6 checks; см. §5).
- Нет прогона на встроенном Windows PowerShell 5.1 (нет среды и нет джобы на main) — риск синтаксиса PS 5.1 снижен сознательно (без `??`/тернарных), но **не** равен проверке на 5.1.
- PR не мержить без явного запроса.
