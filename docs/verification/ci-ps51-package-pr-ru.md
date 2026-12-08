# Отчёт: CI PowerShell 5.1 + упаковка на PR + flake detector

Дата: 2026-12-08 (Europe/Moscow).  
Ветка: `cursor/ci-ps51-package-pr` (база `main` / v0.1.29, SHA tip `d2b32ef96c1ffb2a6e20b24e443c162b4e5c14a9`).  
PR: https://github.com/ca11mebaraka/jazz-scribe/pull/197  
Design: [`docs/design/ci-ps51-package-pr-ru.md`](../design/ci-ps51-package-pr-ru.md).

**Ограничение среды:** локально Windows PowerShell 5.1 недоступен. Всё ниже по PS 5.1 и package-windows проверено только в CI-прогонах (ссылки на run/job).

## 1. Что сделано

| Компонент | Изменение |
|-----------|-----------|
| `powershell51-tests` | Windows, `shell: powershell`, stamp Major=5, Pester на весь `tests/powershell/` |
| `run-powershell-tests.ps1` | Pester ≥5 поверх inbox 3.4; UTF-8 Get-Content на PS&lt;6 |
| UTF-8 BOM | Product/test `.ps1` — иначе PS 5.1 парсит кириллицу как ANSI |
| `package-windows` | Убран `if: push`; на PR full smoke + синтетический O4 |
| `ci_pr_package_logic_smoke.ps1` / `ci_pr_logic_gate_smoke.py` | PackageKind=logic без `-SkipLogic` + gate match/negative |
| `flaky-detector.yml` | `schedule` + `workflow_dispatch`, 3 seed / 3 Pester |
| Не трогали | версия, `CHANGELOG.md`, `docs/release-notes/`, `release.yml` |

## 2. Приёмка (доказательства)

### (1) `$PSVersionTable.PSVersion` = 5.1

Прогон: https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47970194259  
Job: https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47970194259/job/147154036343  

Вывод шага Version stamp:

```text
PSVersion=5.1.26100.33822
PSVersion.Major=5 Minor=1
```

Shell: `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE`.

### (2) Pester на 5.1: passed / skipped

Тот же job, шаг «Pester suites»:

```text
Using Pester 5.9.0 from C:\Program Files\WindowsPowerShell\Modules\Pester\5.9.0
Discovery found 40 tests in 1.33s
Tests Passed: 39, Failed: 0, Skipped: 1
```

| Skipped | Причина |
|---------|---------|
| `culture Sort-Object Word-sort contrast when host diverges from ordinal` | На Windows NLS / PS 5.1 `Sort-Object` совпадает с ordinal для `_`; ICU Word-sort contrast N/A. Ordinal order (`node.exe` before `node_modules`) покрыт предыдущим It. Тест не удалён. |

### (3) `package-windows` не skipped на PR

Run: https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47970194259  
Job Package: https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47970194259/job/147157646063  
Conclusion: **success** (не skipped).  
Шаги: Synthetic logic… → Build portable… → Verify… → Upload.

До: на PR job был skipped (`if: github.event_name == 'push'`, напр. run 47943000801).

### (4) Синтетический гейт падает при подмене (exit 1)

Тот же Package job, шаг «Synthetic logic package + O4 gate (no -SkipLogic)»:

```text
Invoking package-windows.ps1 -PackageKind logic (no -SkipLogic)...
Packaging jazz-scribe 0.1.29 → ... (PackageKind=logic)
O4 match OK exit=0
O4 gate NEGATIVE: drifted runtime (expect exit 1)...
O4 fingerprint DRIFT vs LogicBase - runtime lineage changed; refusing silent logic publish
O4 NEGATIVE OK exit=1 (drift caught)
ci_pr_logic_gate_smoke PASS
ci_pr_package_logic_smoke PASS
```

(Аннотация `##[error]` от `::error::` в stdout гейта при намеренном drift — ожидаема; шаг завершился success, т.к. exit 1 пойман негативной проверкой.)

Локально (Linux, не PS 5.1): `python3 scripts/ci_pr_logic_gate_smoke.py` → тот же NEGATIVE OK exit=1.

### (5) Зелёный CI и wall-clock PR до/после

| Метрика | Значение | Источник |
|---------|----------|----------|
| PR baseline (без package) | **~5.7 мин** | run 47943000801 success, package skipped |
| PR baseline (другие зелёные) | ~6.0–7.5 мин | runs 47937441402, 47941114837, … |
| PR после (этот PR, зелёный) | **~9.9 мин** | run 47970194259, started 05:21:51 Europe/Moscow |
| Отношение | **9.9 / 5.7 ≈ 1.74×** (≤ 2×) | |
| Package job wall | ~2.0 мин | 02:29:46–02:31:44Z |
| Synthetic O4 step | ~6 с | 02:29:56–02:30:02Z |

CI conclusion: **success** (7/7 checks).

## 3. Локальные проверки (не PS 5.1)

- `python3 -m ruff check src tests scripts/ci_pr_logic_gate_smoke.py` — All checks passed  
- `python3 -m pytest` на gate/smoke/ingest/update — зелёные (в т.ч. `test_ci_pr_logic_gate_smoke`)

## 4. Ревью / безопасность (кратко)

- Workflows: `permissions: contents: read`; нет secrets в логах/артефактах.  
- Синтетический шаг не качает предыдущий релиз.  
- `Install-Module Pester` — CurrentUser, SkipPublisherCheck (нужно для inbox 3.4).  
- Flaky detector не на каждый PR (schedule/dispatch).  
- BOM на `.ps1` — совместимость парсера PS 5.1, не смена семантики.

## 5. Что осталось / блокеры

- **Не мержить** PR (по заданию) — ждёт человека.  
- Flaky-detector ещё не гонялся по schedule (workflow добавлен; ручной `workflow_dispatch` опционален).  
- ICU Word-sort contrast на Windows — skipped (см. §2); на ubuntu pwsh по-прежнему проверяется через culture Sort-Object, когда порядок расходится.  
- Блокеров нет.
