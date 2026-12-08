# Дизайн: logic `.env.example` + `runtime_fingerprint.ps1` в архиве

Дата: 2026-12-08 (Europe/Moscow).  
Статус: **implement** (ветка `cursor/logic-fingerprint-archive-25ad`, база `main` @ `4865d0c`).  
Задача: SAV-119 / #14 (P0).  
Связано: ADR-0016, [`release-channels-ru.md`](../runbook/release-channels-ru.md), [`ps1-utf8-bom-windows-ru.md`](ps1-utf8-bom-windows-ru.md).

## 1. Симптомы

1. **Logic apply падает** на настоящей установке 0.1.30 + logic-zip 0.1.31:  
   `ОШИБКА: Не удалось распаковать LogicZip: Could not find item …/extract-logic/.env.example` (exit **4**), `VERSION` не меняется.
2. **Предупреждение** `Не найден runtime_fingerprint.ps1 рядом с updater — logic fingerprint gate ограничен` на portable 0.1.27–0.1.31: в `scripts/` архива только `update-jazz-scribe.ps1` / `.cmd`.

Версию, `CHANGELOG.md`, `docs/release-notes/`, `[project.scripts]`, `RUNTIME_FINGERPRINT` (`sha256:dcf2082b…`) **не меняем**.

## 2. Корневые причины (по факту)

### 2.1. `.env.example` и `Expand-SafeArchive`

Гипотеза про `WinReservedNames` / `$stem = ".env".Split('.', 2)[0]` (пустой stem) и `EndsWith('.')` **не подтвердилась**: для сегмента `.env.example` `EndsWith('.')` = false, пустой stem **не** в reserved.

Истинная причина (Linux **pwsh**, реальный `jazz-scribe-0.1.31-win-x64-logic.zip`):

1. `ZipFileExtensions.ExtractToFile` **успешно** пишет `.env.example`.
2. Сразу после: `(Get-Item -LiteralPath $target).Length` **без `-Force`**.
3. В PowerShell на Unix имена с ведущей `.` считаются hidden → `Get-Item` без `-Force` бросает `Could not find item …/.env.example` при `$ErrorActionPreference=Stop`.
4. `Expand-SafeArchive` abort → `-Mode logic` exit **4**.

На Windows PS 5.1 leading-dot ≠ Hidden attribute; тот же сценарий может пройти без `-Force`. Фикс всё равно нужен: кросс-платформенный updater/CI на pwsh, и в том же файле другие `Get-Item` уже с `-Force`.

**Не** фильтр zip-slip и **не** «скрытый» skip без ошибки — это падение на пост-проверке размера.

### 2.2. `runtime_fingerprint.ps1` вне zip

`scripts/package-windows.ps1` копирует в OutDir только `update-jazz-scribe.ps1` и `.cmd` (~строки 462–463).  
`runtime_fingerprint.ps1` в full/logic поставку не попадает. Logic-delta 0.1.31 не содержит `scripts/` (файлы не менялись относительно 0.1.30).

### 2.3. Поведение fingerprint gate

| Ситуация | Режим | Результат |
|----------|--------|-----------|
| Нет `runtime_fingerprint.ps1` | load | `Write-Warning` «gate ограничен» |
| Нет функции `Get-InstallRuntimeFingerprint` | `-Mode logic` / gate | **Ok=false, Code=4** («нет функции fingerprint») — **не** silent skip |
| Нет функции | `-Mode auto` (logic-candidate) | gate fail → **fallback на full** |
| Fingerprint не совпал | `-Mode logic` | **Code=5** |
| Fingerprint не совпал | `auto` | fallback на full |

Сейчас у пользователя с 0.1.30/0.1.31 при `-Mode logic` падение чаще на **распаковке** (п. 2.1) **до** gate. После фикса expand без скрипта fingerprint в zip gate дал бы exit 4.

`scripts/` вне runtime roots → добавление файла **не** сдвигает `path-size-v1` / `RUNTIME_FINGERPRINT`. Logic-манифест начнёт включать `scripts/runtime_fingerprint.ps1` (и правленый updater) в **следующем** logic-релизе как delta.

## 3. Варианты

| | Суть | Плюсы | Минусы |
|---|------|-------|--------|
| **A. `Get-Item -Force` + copy fingerprint в package** | Минимальный точечный фикс | Совпадает с соседним кодом; PS 5.1-safe | — |
| B. Убрать `.env.example` из logic | Обойти симптом | Ломает контракт logic-eligible | Не чинит hidden Get-Item для других dotfiles |
| C. Считать размер через `FileInfo` only | Обход provider | Тоже ок | Менее единообразно с остальным updater |

**Выбор: A.**

## 4. Решение

1. **`Expand-SafeArchive`**: `Get-Item -LiteralPath $target -Force` (без `??` / тернарников).
2. **`package-windows.ps1`**: копировать `scripts/runtime_fingerprint.ps1` рядом с updater; assert наличия в layout (и BOM через существующий `Assert-PackagedScriptsEncoding`).
3. **Регрессии (Pester)**:  
   - staging содержит `.env.example` после `Expand-SafeArchive` (красный на текущем коде под pwsh/Linux);  
   - layout после copy-хелпера/пакера содержит `scripts/runtime_fingerprint.ps1` (+ BOM).
4. **Негатив gate**: mismatch → exit **5**; (отдельно) отсутствие функции → **4**.
5. **CI Package smoke**: в verify zip проверить `scripts/runtime_fingerprint.ps1`.
6. **Runbook**: как пользователям 0.1.30/0.1.31 получить фикс (старый updater не применит logic из‑за expand; logic-zip текущего 0.1.31 **не** несёт `scripts/`).

## 5. Путь пользователя (chicken-and-egg)

Старый updater **не** сможет накатить logic с исправлением: падает на `.env.example` **до** замены `scripts/`. Даже будущий logic-zip с новыми скриптами бесполезен, пока работает старый `Expand-SafeArchive`.

**Обход:** один раз распаковать **full** следующего релиза (после этого фикса) **поверх** установки (как в [`update-from-0.1.27-bom-ru.md`](../runbook/update-from-0.1.27-bom-ru.md)): `.env` / `meetings` / веса `models` сохраняются. Альтернатива: вручную заменить только `scripts\*.ps1` из full-zip, затем обычный updater.

## 6. Приёмка

1. E2E logic 0.1.30→0.1.31 на Linux pwsh с реальными zip: exit 0, VERSION=0.1.31, fingerprint = манифест, user files целы.
2. В собранном zip есть `scripts/runtime_fingerprint.ps1` (BOM), без предупреждения.
3. Поддельный fingerprint → exit 5.
4. Chain 0.1.29→0.1.30→0.1.31 и rollback на среднем шаге к базе цепочки.
5. Регрессии: red→green; CI PS 5.1 + Package smoke.
