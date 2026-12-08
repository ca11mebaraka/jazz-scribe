# Дизайн: UTF-8 BOM для Windows PowerShell 5.1 (updater)

Дата: 2026-12-08 (Europe/Moscow).  
Статус: **implement** (ветка `cursor/ps1-utf8-bom-guard-91d4`, база `main` / v0.1.31).  
Связано: [#191](https://github.com/ca11mebaraka/jazz-scribe/pull/191) / commit `4264e50` (BOM в 0.1.30+), [`update-windows-ru.md`](../runbook/update-windows-ru.md), ADR-0004.

## 1. Проблема

Windows PowerShell **5.1** читает `.ps1` без BOM как системную ANSI (на RU — CP1251). UTF-8 байты кириллицы, em dash (U+2014) и умных кавычек (U+201C/U+201D) превращаются в «мусор» и ломают разбор токенов → ошибки вида «Отсутствует закрывающий знак "}"».

Затронуты portable-сборки **0.1.22–0.1.29** (`scripts/update-jazz-scribe.ps1`, `runtime_fingerprint.ps1` без BOM). С **0.1.30** BOM уже в репозитории и в full-zip. Пользователь на 0.1.27–0.1.29 **не может** запустить штатный updater: и локальные скрипты, и тот же скрипт внутри полного архива старых релизов без BOM одинаково не парсятся. Архив **0.1.31** содержит файлы **с** BOM.

Версию, `CHANGELOG.md`, `docs/release-notes/`, `[project.scripts]`, правила `runtime_fingerprint.*` **не меняем**.

## 2. Варианты обновления с 0.1.27

| | Суть | Плюсы | Минусы |
|---|------|-------|--------|
| **A. Распаковать full-zip 0.1.31 поверх установки** | Ручная перезапись из свежего архива | Не зависит от сломанного updater; Explorer/«Извлечь сюда» | Нужна аккуратность (не удалять папку целиком) |
| B. Однострочник: скачать zip → запустить новый updater с `-InstallDir` | Backup/rollback updater’а | Двойная загрузка большого zip; длинная команда | |
| C. BOM-less обёртка | Отдельный ASCII-only launcher | Новый код в поставке; не лечит уже установленные деревья | |

**Выбор: A.** Full-zip 0.1.31 уже кладёт `scripts/update-jazz-scribe.ps1` с BOM; в zip нет `.env`, содержимого `meetings/`, весов в `models/` (только `models/manifest.json`) — при распаковке **поверх** без предварительного удаления каталога пользовательские данные сохраняются. B избыточен для P0; C не чинит уже поставленные 0.1.22–0.1.29.

## 3. Решение в репозитории

1. **Статический pytest** (`tests/test_scripts_encoding_bom.py`): байты на диске для всех `scripts/*.ps1` / `scripts/*.cmd`.
   - `.ps1` с не-ASCII → обязан начинаться с `EF BB BF`.
   - `.cmd` → **только ASCII** (без BOM): `cmd.exe` стартует с первой строки; BOM ломает `@echo off`, а UTF-8 без BOM на RU-OEM даёт тот же класс mojibake.
2. **Поставка**: все non-ASCII `.ps1` в `scripts/` уже с BOM на main; `.cmd` привести к ASCII; CI Pester `.ps1` с кириллицей — тоже с BOM.
3. **`package-windows.ps1`**: после копирования в OutDir — assert BOM для non-ASCII `.ps1`, иначе понятный `throw`.
4. **Pester** + упоминание в package smoke (проверка наличия assert в скрипте / копируемых файлов).
5. **Отпечаток**: `runtime_fingerprint` считает только `runtime/python` и `runtime/node` — BOM в `scripts/` **не** сдвигает `RUNTIME_FINGERPRINT`. Logic-манифест хранит sha256 файлов `scripts/` → смена ASCII в `.cmd` меняет hash logic-файла (ожидаемо при следующем logic-релизе), не fingerprint.

## 4. Приёмка

1. Негатив: тест падает без BOM / проходит с BOM (реальный вывод).
2. Таблица всех `scripts/*.{ps1,cmd}` BOM до/после.
3. Инструкция обновления с 0.1.27 в `docs/` (готовый текст пользователю).
4. Зелёный CI: PowerShell 5.1 + Package smoke.
5. Отпечаток не изменён.
