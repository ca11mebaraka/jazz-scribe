# Приёмка: цепочка logic-обновлений

Дата: 2026-12-08 (Europe/Moscow).  
Ветка: `cursor/logic-update-chain`.  
Design: [`docs/design/logic-update-chain-ru.md`](../design/logic-update-chain-ru.md).  
Выбор: **A** (цепочка в updater), не B (составной пакет).  
PR: [#198](https://github.com/ca11mebaraka/jazz-scribe/pull/198) (после merge `main` с #197 / `powershell51-tests`).

## Что сделано

- `-AllowChain` / `-Mode logic-chain`, константа `MaxLogicChainSteps = 3`.
- План **до** загрузки zip: онлайн — GitHub Releases API; офлайн — `logic-manifest.json` из нескольких `-LogicZip` / каталога.
- Последовательный apply с gate на каждом шаге; откат к origin через обратный проход `step_backups`; маркер `mode=logic-chain`.
- Pester: `tests/powershell/LogicUpdateChain.Tests.ps1` (5 обязательных + 2 вспомогательных).
- Документы: design note, runbook/cli, дополнение ADR-0016, design note.
- Fix PS 5.1: в тесте цепочки матч ASCII `limit=3` (Cyrillic в `.ps1` без BOM на Windows PS 5.1 давал mojibake); в Reason добавлен `limit=N`.

Не менялись: версия пакета, `CHANGELOG.md`, `docs/release-notes/`, `release.yml`. PR не мержится.

## Среда проверки (честно)

| Проверка | Результат |
|----------|-----------|
| Локально Windows PowerShell **5.1** | недоступен на этой VM (Linux); проверка через CI |
| `pwsh` 7.7.0 | локально: Pester OK |
| Джоба `PowerShell 5.1 tests (Windows)` | **зелёная** на PR после #197 — см. §4 |
| Реальные logic-zip GitHub | `v0.1.28` / `v0.1.29` |
| Full install база | `jazz-scribe-0.1.27-win-x64.zip` (381 MB) |

## 1) Прогон 0.1.27 → 0.1.29 одной командой (реальные артефакты)

Использованы full `0.1.27` + logic `0.1.28`/`0.1.29` с GitHub Releases.

```text
Цепочка logic: 2 шаг(ов), суммарно ~0.8 МБ
  1/2: 0.1.27 -> 0.1.28
  2/2: 0.1.28 -> 0.1.29
...
EXIT:0
VERSION= '0.1.29'
```

## 2) Провал на середине → VERSION исходная

```text
MIDFAIL_VERSION=0.1.27
MIDFAIL_APP=app-0.1.27
```

## 3) Разрыв 3+ / дырка — отказ без загрузки

```text
GAP_PLAN Ok=False downloads=0
GAP_REASON: ... (лимит 3, limit=3). Full ... -Mode full -Version 0.1.31
HOLE Ok=False downloads=0
```

## 4) Pester: pwsh 7 и Windows PowerShell 5.1 (CI)

### Локально (pwsh 7)

```text
Tests Passed: 46, Failed: 0, Skipped: 0  (ранее на tip до merge main)
LogicUpdateChain.Tests.ps1 отдельно: Passed: 7, Failed: 0, Skipped: 0
```

### CI Windows PowerShell 5.1 (приёмка п.4)

**Зелёный прогон** после фикса ASCII `limit=3` (commit `c1b4b5f`):

- Job: [PowerShell 5.1 tests (Windows)](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47996823229/job/147242198948)
- Run: https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47996823229
- `PSVersion=5.1.26100.33822` (Major=5 Minor=1)
- Pester: **Passed: 46, Failed: 0, Skipped: 1** (discovery 47 tests / 4 files)
- `LogicUpdateChain.Tests.ps1`: все 7 Its зелёные (включая 5 сценариев цепочки)
- Skipped: culture Sort-Object Word-sort contrast (ожидаемо на Windows NLS / PS 5.1)

Ранее на `e706f95` было Passed 45 / Failed 1 из‑за mojibake Cyrillic `лимит 3` в `Should -Match` на PS 5.1 без BOM; исправлено на ASCII `limit=3`.

## 5) ruff / pytest / docs-version-refs

```text
python3 -m ruff check src tests  → All checks passed!
python3 -m pytest -q             → 1274 passed, 2 skipped
docs-version-refs                → True
```

## Безопасность (ревью diff до PR)

- Path traversal / protected paths не ослаблены.
- Backup roots только под InstallDir; имя `.update-backup-yyyyMMdd-HHmmss[-xxxxxxxx]`.
- Откат цепочки к origin; gate до записи на каждом шаге.

## Осталось / блокеры

- Приёмка п.4 по PS 5.1 закрыта (ссылка и счётчики выше).
- PR не мержить без явного запроса.
