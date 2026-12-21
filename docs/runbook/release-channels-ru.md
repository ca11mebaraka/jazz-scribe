# Каналы релизов full и logic (операторский runbook)

Дата сверки с кодом: 2026-12-08 (Europe/Moscow).  
Сверка O4: `gate_logic_fingerprint.py` + `release.yml` (после #193/#194 — fail job, full-zip vs full-zip, ordinal sort).  
Дизайн: [`docs/design/release-channels-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/release-channels-ru.md).  
Связанные runbook’и: [`release-windows-ru.md`](release-windows-ru.md), [`update-windows-ru.md`](update-windows-ru.md), [`portable-windows.md`](portable-windows.md).

Два артефакта одного тега релиза:

| Канал | Имя актива | Назначение |
|-------|------------|------------|
| **full** | `jazz-scribe-<ver>-win-x64.zip` | Первая установка и смена рантайма (~сотни МБ) |
| **logic** | `jazz-scribe-<ver>-win-x64-logic.zip` | Обновление только логики (~МБ), поверх совместимой установки |

Источник имён активов: `AssetRegex` / `LogicAssetRegex` в `scripts/update-jazz-scribe.ps1`. Full-regex **не** матчит `*-logic.zip`.

---

## 1. Как менеджеру выпускать full и logic

Версию пакета, `CHANGELOG.md` и `docs/release-notes/` поднимает человек **до** тега (эта фича их не трогает). Ниже — только сборка и публикация каналов.

### 1.1. Репетиция без публикации (`workflow_dispatch`)

1. GitHub → Actions → workflow **Release** → **Run workflow**.
2. Входы (как в `.github/workflows/release.yml`):
   - `dry_run` (boolean, **default `true`**) — описание: build + verify only, без GitHub Release publish;
   - `candidate_label` (string, default `0.1.23-candidate`) — лейбл имени artifact, **не** bump версии пакета;
   - `compare_builds` (boolean, default `false`) — вторая full-сборка + drift (долго).
3. Что происходит на деле:
   - шаг **Create GitHub Release** выполняется **только** при `startsWith(github.ref, 'refs/tags/')`;
   - для `workflow_dispatch` Release **не** создаётся (публикация завязана на тег, не на чтение `inputs.dry_run` в `if`);
   - артефакт Actions: `jazz-scribe-win-x64-<candidate_label>` — full zip + `.sha256`, при успехе logic — `*-win-x64-logic.zip` + `.sha256`, плюс `SHA256SUMS`.

### 1.2. Публикация тега

1. Поднять версию / CHANGELOG / release-notes (человек).
2. `git tag vX.Y.Z` **только** на `origin/main` HEAD (guard в workflow откажет иначе).
3. Push tag → Release workflow:
   - `package-windows.ps1 -SkipBrowser -PackageKind both` (+ `-LogicBaseVersion` / `-LogicBaseZip` с предыдущего `v*`, если скачали);
   - gate O4 (`scripts/gate_logic_fingerprint.py`): обе стороны — path-size-v1 по **записям full-zip** (текущий vs LogicBase), не обход каталога сборки; при drift — **exit 1**, джоба падает (нет тихого удаления logic); в логе `diff_counts only_in_base=… only_in_current=… size_changed=…` и до 20 строк diff. Без base — logic публикуется as-is с warning;
   - verify full (`verify_release_zip.py` + обязательный `RUNTIME_FINGERPRINT`) и logic (`verify_logic_zip.py`, лимит **32 MiB** = `LOGIC_ZIP_HARD_MAX_BYTES`);
   - staging `dist/release-assets/*` → softprops Create Release.

### 1.3. Что окажется в GitHub Release

При успешном logic:

```text
jazz-scribe-X.Y.Z-win-x64.zip
jazz-scribe-X.Y.Z-win-x64.zip.sha256
jazz-scribe-X.Y.Z-win-x64-logic.zip
jazz-scribe-X.Y.Z-win-x64-logic.zip.sha256
SHA256SUMS
```

Logic **может отсутствовать** в Release (full публикуется), если:

- пустой delta (`build_logic_package.py` exit **2** → packager пропускает logic-zip);
- logic не собрался на этапе packager (до O4).

Превышение 32 MiB / fail `verify_logic_zip` — hard fail шага (релиз не публикуется «тихо» без logic из‑за битого пакета).

**O4 drift vs LogicBase** (есть base zip): джоба **падает целиком** (`gate_logic_fingerprint.py` exit **1**) — ни full, ни logic из этого прогона не публикуются. Это не «Release только с full». Без base — O4 skip, logic может уйти as-is.

Если в Release нет logic (пустой delta) — updater в `-Mode auto` уйдёт на full.

### 1.4. Как проверить состав

```bash
# Full (Linux OK на скачанном zip):
python scripts/verify_release_zip.py path/to/jazz-scribe-X.Y.Z-win-x64.zip --expect-version X.Y.Z
# В новых full обязателен RUNTIME_FINGERPRINT (path-size-v1 + sha256:…).

# Logic:
python scripts/verify_logic_zip.py path/to/jazz-scribe-X.Y.Z-win-x64-logic.zip --expect-version X.Y.Z
```

Ручная сверка Release UI / `SHA256SUMS`: оба имени zip и две строки hash; в logic-zip есть `logic-manifest.json`, **нет** деревьев `runtime/python`, `runtime/node`, `runtime/browser`, `models/` (кроме допустимого `models/manifest.json`), `meetings/`, `logs/`, `.env`.

Локальная упаковка (Windows runner / машина со сборкой):

```powershell
./scripts/package-windows.ps1 -SkipBrowser -PackageKind both `
  -LogicBaseVersion <base> -LogicBaseZip path\to\jazz-scribe-<base>-win-x64.zip
# Отладка без logic: -PackageKind full -SkipLogic
# Только logic из готового OutDir: -PackageKind logic (runtime не пересобирается)
```

Параметры packager: `-PackageKind full|logic|both` (default `both`), `-SkipLogic`, `-LogicBaseVersion`, `-LogicBaseDir`, `-LogicBaseZip`.

---

## 2. Что видит пользователь

Скрипт: `scripts/update-jazz-scribe.ps1` / обёртка `scripts/update-jazz-scribe.cmd`.

### 2.1. Параметры

| Параметр | Значение по умолчанию | Назначение |
|----------|----------------------|------------|
| `-InstallDir` | авто (каталог с `jazz-scribe.cmd` или `.\jazz-scribe`) | Каталог portable-установки |
| `-Version` | последний релиз | Конкретная версия (`0.1.27` или `v0.1.27`) |
| `-Force` | off | Переустановка той же / понижение |
| `-DryRun` | off | План; для кандидата logic **скачивает** маленький logic-zip для проверки совместимости, установку не меняет |
| `-KeepZip` | off | Оставить скачанный zip в InstallDir |
| `-Prerelease` | off | Учитывать pre-release |
| `-Mode` | `auto` | `auto` \| `full` \| `logic` |

Примеры:

```bat
scripts\update-jazz-scribe.cmd
scripts\update-jazz-scribe.cmd -DryRun
scripts\update-jazz-scribe.cmd -Mode full -Version 0.1.27
scripts\update-jazz-scribe.cmd -Mode logic -Version 0.1.27
scripts\update-jazz-scribe.cmd -Mode auto -Force -DryRun
```

### 2.2. Режимы `-Mode`

| Mode | Поведение |
|------|-----------|
| `auto` | Если в релизе есть `*-win-x64-logic.zip`, установка похожа на portable и известна `VERSION` → кандидат logic; при несовместимости / сбое загрузки-распаковки манифеста — **переход на full** с предупреждением. Нет logic-актива / нет VERSION / нет установки → сразу full. |
| `full` | Только full-zip. Logic игнорируется. |
| `logic` | Только logic-zip. Нет актива / несовместимость / нет установки → **ошибка** (без silent fallback на full). |

Выбор канала: функция `Resolve-UpdateChannel` (каналы `full` \| `logic` \| `logic-candidate` \| `none`).

Сообщения на старте (RU): `[info] Режим канала: …`, каталог, версия, токен GitHub (задан/не задан). План: `План: <old> → <new>` и строка про сохранение `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`.

Успех:

- logic: `Готово (канал logic). Установлена версия …` + напоминание `--version` / `--self-check`;
- full: `Готово (канал full). …` + `--self-check`.

### 2.3. Когда logic откажется и почему

Отказ **до записи** в install (кроме очистки temp). При `-Mode logic` код из `Test-LogicManifestCompatible` / ранних проверок; при `auto` — fallback на full (кроме фатальных ошибок скачивания SHA/сети для уже выбранного пути).

Типичные причины (**exit 5** при `-Mode logic`):

| Причина (Reason из кода) | Смысл |
|--------------------------|--------|
| нет portable-установки | `-Mode logic` без существующего install |
| нет актива `*-win-x64-logic.zip` | канал `none` |
| неизвестна установленная версия | нет `VERSION` / не прочитан пакет |
| `установленная < base_version` | слишком старая база для delta (без `-AllowChain`); с `-AllowChain` / `-Mode logic-chain` — план цепочки до `MaxLogicChainSteps` (3), иначе предложение full |
| уже установлена цель / новее цели без `-Force` | нужен `-Force` |
| `runtime_fingerprint` не совпал | другая линейка рантайма → нужен `-Mode full` |
| нет `runtime/python` для fingerprint | нужен full |
| `schema_version` новее поддерживаемой (max **1**) | обновить updater full’ом |
| неизвестный `runtime_fingerprint_algo` (ожидается `path-size-v1`) | несовместимый манифест |
| непустой `post_install` | schema 1 запрещает выполнение |

Прочие ошибки манифеста / staging (**часто code 4**): битый `schema_version`, некорректные version/base, пустой files+deleted, path traversal, size/sha mismatch staging, symlink/reparse, сбой apply/rollback; **нет** `runtime_fingerprint.ps1` рядом с updater (функция fingerprint не загружена) — тоже **code 4**, не silent skip. Несовпадение отпечатка при загруженной функции — **code 5**.

**Пользователям 0.1.30/0.1.31:** если `-Mode logic` пишет `Could not find item …/.env.example` или «Не найден runtime_fingerprint.ps1» — см. абзац в [`update-windows-ru.md`](update-windows-ru.md) (нужен один раз full-zip следующего релиза поверх установки; logic сам updater не починит).

### 2.4. Коды выхода

Из `.NOTES` / `Exit-WithCode` в updater:

| Код | Значение |
|-----|----------|
| `0` | Успех (обновлено, уже актуальная версия, или DryRun-план завершён) |
| `1` | Ошибка аргументов / каталог похож на source checkout без явного `-InstallDir` |
| `2` | Сеть / GitHub API / не удалось скачать |
| `3` | Несовпадение размера или SHA256 актива |
| `4` | Распаковка / установка / откат / повреждённый marker без успешного recovery |
| `5` | Несовместимый logic (fingerprint / schema / base_version / нет logic-актива) при `-Mode logic` |

`auto` при несовместимости logic **не** возвращает 5 — переходит на full.

Токен только из `GITHUB_TOKEN` / `GH_TOKEN` (не из argv).

---

## 3. Как откатиться

### 3.1. Автобэкап

- Full и logic кладут резерв в `.update-backup-<yyyyMMdd-HHmmss>/` в корне установки.
- После **успеха** каталоги backup **не** удаляются (оставляются пользователю).
- При ошибке apply updater вызывает `Invoke-Rollback` из backup.

### 3.2. Маркер `.update-in-progress.json`

Пишется на фазах logic: `backing_up` → `applying` → `finalizing` (поля включают `phase`, `mode`, `target_version`, `backup_root`, …). После успеха маркер удаляется.

### 3.3. Восстановление после обрыва

При **любом** следующем запуске updater **до** выбора канала вызывается `Repair-IncompleteUpdate`:

1. Есть marker + валидный `backup_root` → автооткат, удаление marker, предупреждение: «Восстановлено незавершённое обновление; повторите update.»
2. Marker повреждён (не JSON) → exit **4**, инструкция восстановить из `.update-backup-*` или full-zip и удалить marker.
3. Marker есть, backup нет → exit **4**, файлы установки **не** трогает; восстановить вручную / full-zip, затем удалить marker.

### 3.4. Ручной откат

1. Остановить процессы jazz-scribe.
2. Скопировать файлы из последнего `.update-backup-*` обратно в корень установки (сохраняя относительные пути).
3. Удалить `.update-in-progress.json`, если остался.
4. Проверка: `jazz-scribe.cmd --version`, `jazz-scribe.cmd --self-check`.

### 3.5. Переход на full / предыдущий тег

```bat
scripts\update-jazz-scribe.cmd -Mode full -Version <нужная>
scripts\update-jazz-scribe.cmd -Mode full -Version <предыдущая> -Force
```

Смена линейки рантайма (новый fingerprint) **только** full. Logic не откатывает embed Python/Node.

---

## 4. Типовые проблемы и FAQ

| Симптом | Что делать |
|---------|------------|
| `-Mode auto` качает сотни МБ | Нет совместимого logic (нет актива, drift fingerprint, неизвестна VERSION) — ожидаемо full |
| `-Mode logic` → код 5, «fingerprint не совпал» | Поставить full того же тега: `-Mode full` |
| После обрыва питания update не стартует | Смотрите §3.3; не удаляйте backup до успешного recovery |
| Source checkout вместо portable | Укажите `-InstallDir` на распакованный zip |
| Приватный репо 401/404 | Задайте `GITHUB_TOKEN` / `GH_TOKEN` в окружении |
| SHA256 / size fail (код 3) | Удалите битый zip, проверьте прокси/AV, повторите |
| В Release нет logic-zip | Обычно пустой delta (`LOGIC_EMPTY` / exit 2) — пользователям хватит full. O4 drift при наличии base **валит** Release job (смотреть `only_in_base` / `only_in_current` / `size_changed` в логе), а не публикует full без logic |
| Идентичное logic-дерево (LOGIC_EMPTY) | `build_logic_package` не публикует logic-zip (exit 2); Release ставит `publish_logic=false`; пользователям достаточно full |
| Нужна первая установка | Только full-zip (распаковка) или updater `-Mode full` / `auto` без install |

---

## 5. Ограничения

### 5.1. Остаточный риск fingerprint (N9, accepted)

Алгоритм `path-size-v1` хеширует только `(relative_path, size)` по `runtime/python`+`runtime/node` (без product overlay). **Не ловит** подмену байт внутри файла при том же path и size. Это сознательный компромисс (полный sha256 ~1.5 ГБ отвергнут). Защита от чужой runtime-линейки и смены pin'ов — да; Authenticode / targeted same-size attack — нет. Опциональное усиление (sha256 `python.exe`/`node.exe`/torch libs) — отдельная задача.

### 5.2. Не проверено без Windows PowerShell 5.1

Честно **не** считать проверенным только по Linux `pwsh` / pytest (отчёты QA/DevOps):

1. BOM / `Set-Content -Encoding UTF8` vs ASCII при записи `VERSION` / marker JSON на **Windows PowerShell 5.1**.
2. `HttpWebRequest` Range resume и корпоративный прокси на 5.1 при скачивании full/logic.
3. NTFS reparse / symlink / junction / ADS edge cases при extract/apply.
4. E2E: full → logic с GitHub Release → `jazz-scribe.cmd --version` / `--self-check` / `doctor` на пользовательской Windows без admin.
5. Время обхода fingerprint на ~1.5 ГБ `runtime/python`+`runtime/node` на холодном диске.
6. Блокировки файлов антивирусом во время atomic apply.
7. Живой `workflow_dispatch` / tag Release на GitHub Actions из среды агента (нет `actions:write` у интеграции) — репетицию запускает владелец репо вручную.

Локально/CI прогонялись: pytest fingerprint/verify/build/updater helpers; Pester на **pwsh 7 / Linux** (≠ 5.1). См. отчёты ролей в Project Context.

---

## 6. Быстрые ссылки на код

| Что | Где |
|-----|-----|
| Updater `-Mode`, exit codes, rollback | `scripts/update-jazz-scribe.ps1` |
| Fingerprint twin для install | `scripts/runtime_fingerprint.ps1` (+ `.py`; PS: ordinal `CompareOrdinal`, как Python `str` sort) |
| O4 gate (full-zip vs full-zip) | `scripts/gate_logic_fingerprint.py` |
| Сборка full+logic | `scripts/package-windows.ps1`, `scripts/build_logic_package.py` (отпечаток в манифесте — из full-zip) |
| Verify | `scripts/verify_release_zip.py`, `scripts/verify_logic_zip.py` |
| CI Release | `.github/workflows/release.yml` |
| Design | [`docs/design/release-channels-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/release-channels-ru.md) |
