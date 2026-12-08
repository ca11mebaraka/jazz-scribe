# Дизайн: CI PowerShell 5.1 + упаковка на PR + детектор флейков

Дата: 2026-12-08 (Europe/Moscow).  
Статус: **design → implement** (ветка `cursor/ci-ps51-package-pr`, база `main` / v0.1.29).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Связанные материалы: ADR-0004, ADR-0016, [`release-channels-ru.md`](release-channels-ru.md), `.github/workflows/ci.yml`, `scripts/run-powershell-tests.ps1`, `scripts/gate_logic_fingerprint.py`, `scripts/package-windows.ps1`.

## 1. Проблема

CI не ловил дефекты PowerShell-пути упаковки/обновления на реальном Windows PowerShell **5.1** (продуктовый рантайм updater/packager):

1. Культурный `Sort-Object` ломал ordinal fingerprint (`node.exe` / `node_modules`).
2. `LogicBaseVersion` бросался до проверки `PackageKind` / `-SkipLogic`.
3. Гейт O4 сравнивал каталог с zip и молча выбрасывал logic при drift с **exit 0**.

Факты по текущему `ci.yml` (main @ v0.1.29):

| Факт | Следствие |
|------|-----------|
| Pester только на **pwsh 7** / `ubuntu-latest` | Не эквивалент Windows PS 5.1 |
| `package-windows` с `if: github.event_name == 'push'` | На PR джоба **skipped** |
| Нет schedule/dispatch детектора флейков | `test_ingest_disconnect` и др. падают случайно без сигнала |

Версию пакета, `CHANGELOG.md`, `docs/release-notes/`, `.github/workflows/release.yml` **не трогаем**.

## 2. Варианты

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. Только расширить ubuntu pwsh | Больше тестов на 7.x | Дёшево | Не ловит 5.1-семантику |
| B. Полный package+logic на каждом PR без Skip* | Максимальное покрытие | Медленно (>2× wall-clock) | Нарушает бюджет времени |
| **C. PS 5.1 job + package на PR (-SkipLogic) + синтетический O4 + отдельный flake detector** | Целевое покрытие с бюджетом | Ловит регрессии 5.1 и O4; PR ≤2× | Синтетика ≠ полный release logic |

**Рекомендация: C.**

## 3. Решение

### 3.1. Джоба `powershell51-tests`

- `name: PowerShell 5.1 tests (Windows)`, `runs-on: windows-latest`.
- Checkout с тем же pinned SHA `actions/checkout@11bd719…` (# v4.2.2).
- Шаг Version stamp: `shell: powershell`, печать `$PSVersionTable.PSVersion`, fail если `Major -ne 5`.
- Шаг Pester: `shell: powershell` → `./scripts/run-powershell-tests.ps1` (весь `tests/powershell/`).
- `run-powershell-tests.ps1` обязан ставить/переиспользовать **Pester ≥5** (на образе предустановлен 3.4); без неявной смены major тестов.
- Тесты, принципиально неработающие на 5.1, — `Skip` с комментарием-причиной (не удалять).
- Диагностика ASCII / безопасна для cp1252.

### 3.2. `package-windows` на pull_request

- Убрать `if: github.event_name == 'push'`.
- На PR и push: быстрый full smoke `-SkipBrowser -SkipGigaAM -SkipLogic` (как сейчас на push).
- Добавить лёгкий шаг на **фиктивном** маленьком base-layout **без** `-SkipLogic`: сборка logic-пакета + реальный `scripts/gate_logic_fingerprint.py` на двух синтетических full-zip (без скачивания предыдущего релиза).
- Негатив: искусственный drift → gate **exit 1** (иначе шаг fail).
- Бюджет: wall-clock PR не более чем вдвое vs последние успешные PR (~5.7–7.5 мин на main-gate без package; package на main ≈ 2 мин).

### 3.3. Детектор флейков

- Отдельный workflow `.github/workflows/flaky-detector.yml`: `workflow_dispatch` + `schedule` (не на каждый PR).
- 3 итерации с разными seed через pytest-randomly (`--randomly-seed=N`, plugin `randomly`).
- Наборы: `tests/test_ingest_disconnect.py`, `tests/test_update_jazz_scribe.py`, Pester `tests/powershell/` где применимо.
- Fail, если pass/fail меняется между итерациями.

## 4. Риски и границы

- Локально Windows PowerShell 5.1 в этой среде **нет** — приёмка только по CI run/job.
- Синтетический O4 не заменяет release.yml O4 на реальных full-zip.
- Flaky detector — дешёвый сигнал, не полный flake-hunt на 20 seeds.

## 5. Приёмка (доказательства)

1. Вывод `$PSVersionTable.PSVersion` из `powershell51-tests` (Major 5).
2. Число прошедших Pester на 5.1 + список Skip с причинами.
3. Ссылка на PR-run, где `package-windows` **не** skipped.
4. Доказательство: синтетический gate падает при подмене (exit 1).
5. Зелёный CI + wall-clock PR до/после (≤2×).
