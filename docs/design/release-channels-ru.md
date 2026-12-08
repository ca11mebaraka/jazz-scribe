# Дизайн: каналы релизов full и logic

Дата: 2026-12-07 (Europe/Moscow); сверка O4/fingerprint с кодом: 2026-12-08.  
Статус: **design** (реализация на `main`; §4.5 / O4 синхронизированы с `gate_logic_fingerprint.py` и packager after #193/#194).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Бриф: Project Context `internal/release-channels-brief.md`.  
Связанные материалы: [`docs/runbook/release-channels-ru.md`](../runbook/release-channels-ru.md), [`docs/runbook/release-windows-ru.md`](../runbook/release-windows-ru.md), [`docs/runbook/update-windows-ru.md`](../runbook/update-windows-ru.md), [`docs/runbook/portable-windows.md`](../runbook/portable-windows.md), ADR-0004, `scripts/package-windows.ps1`, `scripts/update-jazz-scribe.ps1`, `scripts/verify_release_zip.py`, `.github/workflows/release.yml`, `.github/workflows/ci.yml`.

## 1. Цель и контекст

Portable zip ~381 МБ (~1.6 ГБ распакованный); **~98 % объёма — рантаймы** (`runtime/python`, `runtime/node`), код приложения — доли процента. Сейчас любое исправление логики заставляет скачивать полный zip.

Нужны два артефакта одного тега релиза:

| Канал | Имя актива | Назначение |
|-------|------------|------------|
| **full** | `jazz-scribe-<ver>-win-x64.zip` | Первая установка и смена рантайма (как сейчас) |
| **logic** | `jazz-scribe-<ver>-win-x64-logic.zip` | Обновление только логики (~2–3 МБ), поверх совместимой установки |

Updater (`scripts/update-jazz-scribe.ps1`) получает `-Mode auto|full|logic` (по умолчанию `auto`): при совместимом logic-пакете — лёгкое обновление, иначе полный zip. Поведение текущего full-пути **не ломать**.

Язык кода, комментариев и сообщений пользователю — русский (как в брифе). Версию пакета, `CHANGELOG.md` и `docs/release-notes/` в рамках этой фичи **не менять** (релиз выпускает человек).

## 2. Рекомендуемый подход (сравнение)

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. Только sparse-delta без полного дерева логики | В zip только отличающиеся файлы vs `base_version` | Минимальный размер | Сложнее отладка; риск пропустить файл при ошибке сравнения |
| B. Всегда полный «logic tree» целиком | Каждый logic-zip = полный снимок всех logic-путей версии | Простота применения | Больше размер; `node_modules` раздувает пакет |
| **C. Sparse-delta + явный манифест + fingerprint (рекомендация)** | Delta относительно базы; `files[]`/`deleted[]`; отказ при чужом fingerprint | Соответствует брифу; атомарность и безопасность проверяемы | Нужна чёткая граница «что считается runtime vs logic» |

**Рекомендация: C.** Ниже — нормативный дизайн C.

## 3. Формат `logic-manifest.json`

Файл лежит **в корне** logic-zip (рядом с относительными путями файлов логики). Кодировка UTF-8 без BOM. JSON object, ключи в snake_case.

### 3.1. Версия схемы

Поле `schema_version` (integer). Стартовое значение: **`1`**.

Правила совместимости:

- Установщик отказывается, если `schema_version` **больше** поддерживаемой им максимальной (неизвестный формат).
- Установщик **может** принимать меньшие известные версии (пока есть только `1`).
- Смена семантики полей → новая major schema (`2`, …), не «тихий» reuse полей.

### 3.2. Схема (schema_version = 1)

```json
{
  "schema_version": 1,
  "version": "0.1.27",
  "base_version": "0.1.26",
  "runtime_fingerprint": "sha256:0123…abcd",
  "runtime_fingerprint_algo": "path-size-v1",
  "created_utc": "2026-12-07T18:00:00Z",
  "files": [
    {
      "path": "bridge/browser/join_host.bundle.js",
      "sha256": "…64 hex lowercase…",
      "size": 12345
    }
  ],
  "deleted": [
    "bridge/obsolete.js"
  ],
  "post_install": []
}
```

| Поле | Тип | Обязательность | Описание |
|------|-----|----------------|----------|
| `schema_version` | int | да | Версия схемы манифеста |
| `version` | string | да | Целевая semver продукта (как в `VERSION` / `pyproject`), **без** префикса `v` |
| `base_version` | string | да | Минимальная установленная версия, поверх которой пакет применим (см. §5) |
| `runtime_fingerprint` | string | да | `sha256:` + 64 hex **или** голый 64 hex; канон при записи — `sha256:` + lowercase |
| `runtime_fingerprint_algo` | string | да | Идентификатор алгоритма; для v1 всегда `path-size-v1` |
| `created_utc` | string | нет | ISO-8601 UTC метка сборки (диагностика) |
| `files` | array | да | Список файлов в пакете (может быть `[]` только если есть непустой `deleted` — иначе бессмысленный пакет) |
| `files[].path` | string | да | Относительный путь POSIX-сепараторами `/`, без ведущего `/`, без `..` |
| `files[].sha256` | string | да | SHA-256 содержимого, 64 hex lowercase |
| `files[].size` | int | да | Размер в байтах (≥ 0), должен совпасть с фактическим |
| `deleted` | array of string | да | Пути к удалению при применении (может быть `[]`) |
| `post_install` | array of string | нет | Зарезервировано; **в schema 1 рекомендуется `[]` или отсутствие** (см. §4.4) |

Инварианты валидации (сборка и установка):

1. `version` и `base_version` проходят тот же `Normalize-VersionString`, что updater.
2. `Compare-SemVer(base_version, version) < 0` (база строго старше цели).
3. Все `files[].path` и `deleted[]` — безопасные относительные пути (§7).
4. Множества `files[].path` и `deleted` **не пересекаются**.
5. В zip для каждого `files[].path` есть ровно один entry; лишних файлов кода вне манифеста (+ сам манифест) быть не должно (жёсткий gate verify).
6. `size` и `sha256` совпадают с байтами в zip.

### 3.3. Сопутствующий маркер в full-zip

В **full**-раскладке при упаковке писать файл `RUNTIME_FINGERPRINT` (корень установки, ASCII):

```text
path-size-v1
sha256:<64 hex>
```

Назначение: быстрое сравнение без повторного обхода (обход всё равно остаётся fallback, если файла нет — старые установки). Logic-zip **не обязан** содержать этот файл в `files[]`; updater после успешного logic-обновления **не меняет** `RUNTIME_FINGERPRINT` (рантайм не трогали). После full-обновления файл перезаписывается вместе с деревом.

## 4. `runtime_fingerprint` (algo `path-size-v1`)

### 4.1. Что входит в отпечаток

Обход **только файлов** (не каталогов) под:

- `runtime/python/**`
- `runtime/node/**`

**Исключения из отпечатка (product overlay):**

| Исключить (case-insensitive match пути) | Почему |
|-----------------------------------------|--------|
| `runtime/python/Lib/site-packages/jazz_scribe/` | Код продукта; меняется logic-каналом |
| `runtime/python/Lib/site-packages/jazz_scribe-*.dist-info/` | Метаданные того же пакета |
| `runtime/python/Lib/site-packages/__editable__.*jazz_scribe*` | На случай editable (в portable обычно нет) |

**Не входят в отпечаток (и не в logic):** `runtime/browser/**` (пользовательский/кэш Chromium; full-updater уже preserve), `models/`, `meetings/`, `logs/`, `.env`.

`bridge/` и `bridge/node_modules` — **не** часть fingerprint: это логика/её зависимости; обновляются logic-пакетом при изменении.

### 4.2. Нормализация пути и регистра

Для каждой включённой записи:

1. Взять путь относительно корня установки / staging full-layout.
2. Заменить `\` → `/`.
3. Убрать ведущие `./` и лишние `/`.
4. Привести к **lowercase** (Windows case-insensitive FS; иначе один и тот же tree даст разный хеш на разных регистрах имён).
5. Пара: `(normalized_path, size_bytes)` где `size` — длина файла на диске (`FileInfo.Length` / `stat.st_size`).

Симлинки / reparse points **не хешируются как обычные файлы**: при обходе сборки и при проверке установки такие записи → **ошибка** (portable layout обязан быть плоским копированием файлов).

### 4.3. Порядок и формат хеша

1. Отсортировать пары лексикографически по `normalized_path` (ordinal, уже lowercase).
2. Сериализовать каждую пару в UTF-8 строку: `{path}\n{size}\n` (десятичный size без пробелов).
3. Конкатенировать в этом порядке.
4. SHA-256 от байтов конкатенации → hex lowercase.
5. Каноническая запись: `sha256:<hex>` и `runtime_fingerprint_algo: "path-size-v1"`.

Псевдокод:

```text
lines = sort_by_path([f"{path}\n{size}\n" for each file])
digest = SHA256("".join(lines).encode("utf-8"))
```

### 4.4. Последствия выбора `(path, size)` — что ловится / не ловится

| Ловится | Не ловится |
|---------|------------|
| Добавление/удаление файла рантайма | Подмена содержимого **при том же path и size** (коллизия размера) |
| Смена размера файла (обновление wheel/DLL) | Перестановка байт внутри файла той же длины |
| Смена версии embed Python/Node (другие пути/размеры) | Права/ACL/mtime |
| Случайный «битый» runtime с другим набором DLL | Злоумышленная подмена same-size (нужен full sha256 содержимого — сознательно отвергнуто из‑за ~1.5 ГБ) |

**Почему не полный sha256 содержимого:** обход 1.5 ГБ на каждой проверке обновления неприемлем на слабых машинах и в CI verify. `(path, size)` — осознанный компромисс: главная защита от «logic поверх чужого/битого рантайма» и от смены мажорных зависимостей; не замена Authenticode и не защита от targeted same-size attack.

**Остаточный риск (N9 / Q1, accepted):** path-size-v1 **не** обнаруживает подмену содержимого файла при **том же** `path` и `size` (например targeted same-size DLL). Это задокументированный компромисс; усиление (выборочный sha256 критичных бинарей) — отдельное решение, не блокер schema 1. Updater **всегда пересчитывает** fingerprint обходом и сверяет с `RUNTIME_FINGERPRINT` (mismatch → отказ); файл не является единственным источником истины.

**Следствие для релиз-процесса:** любое изменение pin'ов Python/Node/torch/gigaam → новый fingerprint → logic с предыдущей базы **не применится** → пользователи уйдут в full (ожидаемо).

### 4.5. Где считается

| Место | Роль |
|-------|------|
| `scripts/package-windows.ps1` + `runtime_fingerprint.py` | Канон для релиза: после `Compress-Archive` — `--sync-from-zip` по **записям full-zip** (не обход OutDir: zip может не включить часть путей). Тот же zip-fingerprint → `RUNTIME_FINGERPRINT` в layout и `runtime_fingerprint` в logic-manifest (`--fingerprint-from-zip`) |
| `scripts/gate_logic_fingerprint.py` (O4 в `release.yml`) | Сравнивает path-size-v1 **текущего full-zip** с **base full-zip**. Drift → **exit 1** (fail job), диагностика `only_in_base` / `only_in_current` / `size_changed` (лимит строк). Нет silent drop logic |
| `scripts/update-jazz-scribe.ps1` | Читает `RUNTIME_FINGERPRINT` если валиден; иначе пересчитывает обходом; сравнивает с манифестом |
| `scripts/verify_release_zip.py` / `verify_logic_zip.py` | Пересчёт/сверка для full и logic артефактов в CI |

Рекомендация: **общий алгоритм в Python** (`scripts/runtime_fingerprint.py`) для Linux CI + тонкая PS-обёртка/вызов на Windows, плюс зеркальная функция в PS для установки без зависимости от внешнего python в PATH (portable python можно использовать, если уже есть установка; для bootstrap full — только PS).

Практичный контракт: **PS 5.1 реализует тот же `path-size-v1`** (источник истины для updater на чистой машине); сортировка путей — **ordinal** (`[string]::CompareOrdinal` в `.ps1`, `list.sort` по `str` в Python — не culture word-sort). Python-тест / Pester сверяют фикстуры, чтобы алгоритмы не разъехались.

## 5. Семантика `base_version` и сравнение версий

Использовать существующие `Normalize-VersionString` / `Compare-SemVer` из `scripts/update-jazz-scribe.ps1` (уже покрыты `tests/test_update_jazz_scribe.py` и Pester).

Logic-пакет **применим**, если одновременно:

1. Установка похожа на portable (`jazz-scribe.cmd`, не source checkout без явного `-InstallDir`).
2. Известна установленная версия `installed` (из `VERSION` или `jazz_scribe.__version__`).
3. `Compare-SemVer(installed, base_version) >= 0`.
4. `Compare-SemVer(installed, version) < 0` **или** `-Force` при равенстве (переустановка той же logic-версии).
5. При `Compare-SemVer(installed, version) > 0` без `-Force` — как сейчас: не понижать, exit 0 с предупреждением.
6. `runtime_fingerprint` установки == манифесту (после нормализации префикса `sha256:`).

**Смысл `base_version`:** нижняя граница линейки с **тем же** runtime fingerprint, относительно которой собран delta. Типично packager ставит:

- предыдущий опубликованный semver с тем же fingerprint, **или**
- первую версию после смены рантайма (начало новой fingerprint-линейки).

**Пропуск версий:** delta **кумулятивный** относительно `base_version`: в `files[]` — целевое содержимое всех logic-путей, изменившихся между деревом базы и деревом `version`; в `deleted[]` — пути, исчезнувшие с базы. Установка `base_version ≤ installed < version` получает конечное состояние `version` по logic-путям. Файлы пользователя вне logic-множества не трогаются.

**Нет `VERSION` / неизвестная версия:** `auto` и `logic` **не** применяют logic (нет базы сравнения); `auto` откатывается на full; `logic` — ошибка с понятным RU-сообщением.

## 6. Состав logic-пакета

### 6.1. Запрещено включать (и verify должен падать)

- `runtime/python/**` кроме product overlay `jazz_scribe` / `jazz_scribe-*.dist-info` (см. ниже)
- `runtime/node/**`
- `runtime/browser/**`
- `models/**` (кроме отсутствия; `models/manifest.json` — **логика каталога моделей**, включать **можно** как logic-файл)
- `meetings/**`, `logs/**`
- `.env` (секреты пользователя)
- абсолютные пути, `..`, symlink entries

### 6.2. Разрешённые корни (logic-eligible)

| Корень / маска | Примечание |
|----------------|------------|
| `jazz-scribe.cmd`, `jazz-scribe.ps1` | Лаунчеры |
| `VERSION` | Обязателен в `files[]` при любом logic-релизе (целевая версия) |
| `LICENSE`, `README.txt`, `.env.example` | Документы поставки |
| `scripts/update-jazz-scribe.ps1`, `scripts/update-jazz-scribe.cmd` | Updater (логика обновления) |
| `docs/runbook/**` | Поставляемые runbook'и |
| `prompts/**` | Если есть в full layout |
| `bridge/**` | Исходники, browser bundle, scripts, **и** изменившиеся файлы `node_modules` |
| `models/manifest.json` | Манифест весов (не сами веса) |
| `runtime/python/Lib/site-packages/jazz_scribe/**` | Установленный пакет продукта |
| `runtime/python/Lib/site-packages/jazz_scribe-*.dist-info/**` | dist-info пакета |
| `logic-manifest.json` | Только в корне zip; **не** копируется в install как прикладной файл (или копируется в `logic-manifest.json` для аудита — см. открытый вопрос Q3) |
| `RUNTIME_FINGERPRINT` | Не входит в logic-delta |

### 6.3. Как определять изменившиеся файлы относительно базы

На сборке (после полного full-layout версии `version`):

1. Иметь эталон дерева базы: предыдущий full-zip с тегом `base_version` **или** кэш layout с тем же fingerprint (в CI — скачать release asset / artifact предыдущего тега; для первой logic-линейки после смены runtime — база = тот же layout до подмены logic-файлов невозможно → `base_version` = предыдущая версия с **идентичным** fingerprint, иначе logic не выпускать / выпускать с `files[]` = полный logic tree).
2. Построить множество logic-eligible путей в `version` и в `base`.
3. Для каждого пути в `version`: если отсутствует в базе или `sha256`/`size` отличаются → добавить в `files[]` и положить файл в logic-zip.
4. Для каждого logic-eligible пути в базе, отсутствующего в `version` → `deleted[]`.
5. Всегда включать актуальный `VERSION` и обновлённый updater, если они отличаются (почти всегда `VERSION`).
6. **Не** пересобирать embed Python/Node для logic: только diff поверх уже собранного full OutDir (`package-windows.ps1` сначала full layout, затем `New-LogicPackage` без повторного runtime bootstrap).

Оптимизация размера: не включать неизменённые `bridge/node_modules/**`. Если `npm` поменял lock — в delta попадут только отличающиеся файлы.

### 6.4. `post_install`

Schema 1: **не выполнять произвольные команды**. Поле留 round-trip (`[]`). Предпочтение брифа — класть уже собранный `join_host.bundle.js` в пакет (уже делается на full-сборке). Любой будущий allowlist команд — только schema ≥ 2 и отдельный security review.

## 7. Защита путей (path traversal, абсолютные, симлинки)

Единые правила для **манифеста** и **zip entries** (расширение существующего `Expand-SafeArchive`):

Отвергать (установка abort + rollback если уже начат apply):

1. Пустой путь, путь только из `.` / разделителей.
2. Абсолютные: ведущий `/`, `\`, `X:`, UNC `\\`.
3. Любой сегмент `..`.
4. Нулевой байт в имени.
5. После `GetFullPath(Join(dest, path))` — путь вне каталога назначения (zip-slip), сравнение case-insensitive на Windows.
6. Zip entry, указывающий на symlink/reparse (если API отдаёт; иначе после extract — `Test-Path` + проверка атрибутов `ReparsePoint` до копирования в install): **не применять**.
7. В манифесте путь с `\` — нормализовать к `/` при чтении **или** отвергать; канон записи — только `/`.

Те же проверки — в `verify_logic_zip` до публикации.

## 8. Атомарное применение logic-обновления

Требование: **полуобновлённого состояния быть не должно** с точки зрения пользователя; при сбое — откат к pre-update logic-файлам.

### 8.1. Каталоги и маркеры

В корне установки:

| Путь | Назначение |
|------|------------|
| `.logic-update-work-<guid>/` | Рабочий каталог (скачанный zip, extract, staging) — предпочтительно под `%TEMP%`, не обязан жить в InstallDir |
| `.update-backup-<yyyyMMdd-HHmmss>/` | Бэкап затронутых файлов (как у full сегодня) |
| `.update-in-progress.json` | Журнал незавершённого обновления (маркер) |

Формат маркера:

```json
{
  "phase": "verified|backing_up|applying|finalizing",
  "mode": "logic",
  "target_version": "0.1.27",
  "backup_root": "C:\\…\\.update-backup-…",
  "started_utc": "…",
  "files_total": 12,
  "files_applied": 3
}
```

### 8.2. Алгоритм (успех)

1. **Preflight:** resolve install; прочитать версии; выбрать asset; скачать; проверить size + SHA256 актива (как full).
2. **Extract** zip в staging через `Expand-SafeArchive`.
3. **Read + validate** `logic-manifest.json` (схема, пути, пересечения).
4. **Fingerprint gate:** сравнить; при mismatch — **отказ до любых записей в install** (кроме очистки temp).
5. **base_version gate:** аналогично, до записи.
6. **Verify staging files:** для каждого `files[]` — существование, `size`, `sha256` байтов на диске.
7. **Write marker** `phase=backing_up`.
8. **Backup:** для каждого path из `files[]∪deleted[]`, если файл существует в install — копировать в backup с тем же relative path; манифест backup (`replaced` / `will_delete` / `added`).
9. **Marker** `phase=applying`.
10. **Apply deletes** (сначала удаления, потом записи — меньше риск name collisions).
11. **Apply files:** копировать из staging в install (создавая каталоги).
12. **Marker** `phase=finalizing`: обновить `VERSION` (если ещё не в `files[]` — обязан быть); удалить marker; опционально удалить backup по политике (§10).
13. Сообщить успех; напомнить `jazz-scribe.cmd --version` и `--self-check`.

### 8.3. Откат при ошибке

При исключении на фазах `backing_up` / `applying` / `finalizing`:

1. Вызвать `Invoke-Rollback` по backup manifest (уже есть для full — расширить действиями `will_delete` → восстановить из backup; `added` → удалить).
2. Удалить marker **только после** успешного отката; если откат неполный — оставить marker + RU-инструкцию.
3. Exit code **4** (как сейчас для ошибок установки/отката).

### 8.4. Восстановление после обрыва (повторный запуск)

При старте Main, до выбора режима:

1. Если есть `.update-in-progress.json`:
   - если `backup_root` существует и валиден → **автоматический откат**, удаление marker, сообщение «восстановлено незавершённое обновление; повторите update»;
   - если backup отсутствует → не трогать install-файлы наугад; exit **4** с инструкцией восстановить из `.update-backup-*` вручную или поставить full-zip.
2. Не начинать новое обновление поверх «чужого» marker без завершения recovery.

### 8.5. Отличие от текущего full `Invoke-SafeUpdate`

Full сегодня копирует **все** файлы staging с preserve-списком, без per-file sha256 после extract. Logic — **строже**: обязательный per-file sha256 до apply + marker journal. Full-путь сохранить; journal marker можно позже унифицировать (не блокер v1 logic).

## 9. Выбор режима `-Mode auto|full|logic`

Новый параметр: `[ValidateSet('auto','full','logic')][string]$Mode = 'auto'`.

| Mode | Поведение |
|------|-----------|
| `full` | Только full-asset (текущий `AssetRegex`). Logic игнорируется. |
| `logic` | Только logic-asset. Нет актива / fingerprint / base_version fail → **ошибка** (не silent fallback). |
| `auto` | 1) Если в релизе есть logic-asset → скачать **сначала его** (дёшево), проверить совместимость; при OK — logic apply. 2) Иначе или при несовместимости — скачать full и существующий full apply. Сообщать пользователю выбранный канал. |

Поиск активов:

- Full: существующий `$script:AssetRegex = '^jazz-scribe-(?<ver>…)-win-x64\.zip$'` — **не** должен матчить `*-logic.zip` (уже не матчит: нет суффикса перед `.zip`).
- Logic: новый `$script:LogicAssetRegex = '^jazz-scribe-(?<ver>…)-win-x64-logic\.zip$'`.

DryRun: печатать какой канал был бы выбран и почему (есть/нет logic, fingerprint, base_version) **без** загрузки при возможности; если для решения нужен манифест — в DryRun либо пропустить скачивание и писать «потребуется проверка манифеста», либо скачать только logic (маленький) — **рекомендация:** в DryRun при наличии logic-URL скачивать logic для честного плана (≤ нескольких МБ).

Новый exit code (рекомендация):

| Код | Значение |
|-----|----------|
| 5 | Несовместимый logic (fingerprint / schema / base_version) при `-Mode logic` |

`auto` при несовместимости logic **не** возвращает 5 — переходит на full.

## 10. Имена артефактов и ассеты GitHub Release

На тег `vX.Y.Z` публиковать:

```text
jazz-scribe-X.Y.Z-win-x64.zip
jazz-scribe-X.Y.Z-win-x64.zip.sha256
jazz-scribe-X.Y.Z-win-x64-logic.zip
jazz-scribe-X.Y.Z-win-x64-logic.zip.sha256
SHA256SUMS          # обе строки hash  filename
```

`softprops/action-gh-release` `files:` расширить glob'ами `*-logic.zip` и checksums.  
Artifact upload в dry-run — оба zip.  
CI `package-windows` (smoke) может собирать logic только если full layout уже есть; на PR по-прежнему можно не собирать полный GigaAM — logic diff тестировать фикстурами.

## 11. Совместимость с текущим full-обновлением

- Параметры `-InstallDir`, `-Version`, `-Force`, `-DryRun`, `-KeepZip`, `-Prerelease` без изменений семантики.
- Preserve: `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`, локальные конфиги — для **full** как сейчас; для **logic** эти пути и так вне пакета.
- Старые установки без `RUNTIME_FINGERPRINT`: пересчёт обходом; при невозможности (нет `runtime/python`) → только full.
- Релизы без logic-актива: `auto` ≡ прежнее поведение.
- Source-checkout guard без изменений.
- Токен только из `GITHUB_TOKEN` / `GH_TOKEN`.

## 12. Стратегия отката для пользователя

| Ситуация | Действие |
|----------|----------|
| Сбой mid-update | Автооткат из `.update-backup-*`; повтор `update` |
| Logic установился, приложение «сломалось» | `scripts\update-jazz-scribe.cmd -Mode full -Version <prev>` или `-Force` на предыдущий тег; либо ручное копирование из `.update-backup-*` |
| Нужен предыдущий major runtime | Только **full** предыдущего тега (logic не откатит fingerprint) |
| Хочет остаться на текущей | Не запускать update; backup каталоги можно удалить после успешного `--self-check` |

Документация оператора (отдельная задача): `docs/runbook/release-channels-ru.md` — как выпускать оба канала, что видит пользователь, как откатиться. Этот design **не** заменяет runbook.

## 13. Изменения в сборке и CI (контракт для реализации)

### 13.1. `scripts/package-windows.ps1`

После успешного full layout + optional zip:

1. Вычислить fingerprint → записать `RUNTIME_FINGERPRINT`.
2. Построить logic-manifest + logic-zip **без** повторной установки runtime.
3. Параметры (предложение): `-SkipLogic` для отладки; base_version через `-LogicBaseVersion` или авто из git tag / файла.

Вынести тяжелую логику diff/manifest в:

- `scripts/runtime_fingerprint.py` (+ `.ps1` twin для updater)
- `scripts/build_logic_package.py` или `scripts/New-LogicPackage.ps1`

### 13.2. `scripts/verify_release_zip.py`

Сохранить full-гейты. Добавить `scripts/verify_logic_zip.py` **или** режим `--kind full|logic`:

- наличие `logic-manifest.json`;
- schema_version;
- нет forbidden roots;
- каждый `files[]` в архиве с верным sha/size;
- нет zip-slip имён;
- soft size gate для logic (например hard fail > 32 МиБ — защита от случайного включения runtime).

### 13.3. `.github/workflows/release.yml`

- Сборка обоих zip;
- SHA256 для обоих;
- verify full + logic;
- publish оба (+ checksums);
- upload-artifact оба.

### 13.4. `.github/workflows/ci.yml`

- Job `powershell-tests`: новые Pester-кейсы.
- Pytest на алгоритм fingerprint / verify logic (Linux).
- Не требовать полную Windows GigaAM-сборку на каждый PR для logic unit-тестов.

## 14. Декомпозиция на задачи по ролям

Одна задача — один профиль. Порядок: Архитектор (этот документ) → Разработчик → QA → DevOps → Безопасность → Оператор. PR с реализацией не мержить, пока роли не приложили доказательства.

### 14.1. Разработчик

| ID | Задача | Файлы |
|----|--------|-------|
| D1 | Реализовать `path-size-v1` | `scripts/runtime_fingerprint.py`, `scripts/runtime_fingerprint.ps1` (или функции в updater) |
| D2 | Сборка logic-zip + manifest из full OutDir | `scripts/package-windows.ps1`, `scripts/build_logic_package.py` (или `.ps1`) |
| D3 | `-Mode auto\|full\|logic`, выбор актива, fingerprint/base gates, атомарный apply + marker | `scripts/update-jazz-scribe.ps1`, при необходимости `.cmd` help |
| D4 | Verify logic-пакета | `scripts/verify_logic_zip.py` и/или расширение `verify_release_zip.py` |
| D5 | Зеркало semver/regex тестов под новые имена активов | `tests/test_update_jazz_scribe.py`, `tests/test_verify_logic_zip.py`, `tests/test_runtime_fingerprint.py` |
| D6 | Pester: fingerprint mismatch отказ; атомарность/откат; выбор auto | `tests/powershell/UpdateJazzScribe.Tests.ps1`, новый `tests/powershell/LogicUpdate.Tests.ps1`, `tests/powershell/PackageWindows.Tests.ps1` |

Без bump версии / CHANGELOG / release-notes.

### 14.2. QA

| ID | Проверка | Где / как |
|----|----------|-----------|
| Q1 | Unit: нормализация путей fingerprint (регистр, `\`) | `pytest tests/test_runtime_fingerprint.py` |
| Q2 | Unit: verify отклоняет runtime внутри logic-zip | `pytest tests/test_verify_logic_zip.py` |
| Q3 | Pester: отказ при чужом fingerprint **до** записи | `LogicUpdate.Tests.ps1` |
| Q4 | Pester: искусственный сбой mid-apply → откат; повторный запуск с marker | то же |
| Q5 | Pester/интеграция: `auto` выбирает logic при совместимости и full при отсутствии logic | то же + dry fixtures |
| Q6 | Статика: full AssetRegex не матчит `*-logic.zip` | `tests/test_update_jazz_scribe.py` |
| Q7 | Регресс full-пути: существующие `UpdateJazzScribe.Tests.ps1` + `test_update_jazz_scribe.py` зелёные | CI job `powershell-tests`, `test` |
| Q8 | На Windows (release dry-run): после logic — `jazz-scribe.cmd --version` и `--self-check` | `release.yml` / ручной чеклист; **явно пометить, если нет доступа к Windows PowerShell 5.1** |

### 14.3. DevOps / релиз

| ID | Задача | Файлы |
|----|--------|-------|
| O1 | Публикация обоих активов + SHA256SUMS | `.github/workflows/release.yml` |
| O2 | Artifact dry-run включает logic | то же |
| O3 | Обновить `scripts/release_checklist.py` гейтами на logic (если применимо) | `scripts/release_checklist.py` |
| O4 | Drift fingerprint vs LogicBase → **fail job** (`gate_logic_fingerprint.py`, full-zip vs full-zip; не silent delete logic) | `scripts/gate_logic_fingerprint.py`, `.github/workflows/release.yml` |

### 14.4. Безопасность / ревью

| ID | Фокус | Артефакты |
|----|-------|-----------|
| S1 | Zip-slip / absolute / symlink в logic apply | review `Expand-SafeArchive` + новые проверки манифеста |
| S2 | Запрет `post_install` команд в schema 1 | review манифеста |
| S3 | Токен GitHub по-прежнему не в argv | review updater |
| S4 | Same-size fingerprint residual risk — принять или эскалировать заказчику | этот design §4.4 / Q1 ниже |
| S5 | Logic-zip не содержит `.env`, моделей, meetings | verify gates |

### 14.5. Оператор / документация

| ID | Задача | Файлы |
|----|--------|-------|
| P1 | Runbook двух каналов | **новый** `docs/runbook/release-channels-ru.md` |
| P2 | Обновить update/portable/release runbook ссылками | `docs/runbook/update-windows-ru.md`, `portable-windows.md`, `release-windows-ru.md`, `docs/runbook/README.md` |
| P3 | Таблица «что видит пользователь» + откат | в release-channels runbook |

## 15. Ограничения Windows PowerShell 5.1

Реализация updater/packaging helpers обязана работать на **Windows PowerShell 5.1** без админа и без внешних модулей:

| Тема | Ограничение / практика |
|------|------------------------|
| Синтаксис | Нет `??`, `?:`, ternary; нет `&&` / `||` как в bash (в 5.1); использовать `if ($null -eq $x)` / `if (-not $x)` |
| StrictMode | Уже `Set-StrictMode -Version Latest` — не читать отсутствующие свойства PSCustomObject без проверки |
| JSON | Одиночный элемент массива из `ConvertFrom-Json` → не массив: всегда `@($x)` |
| UTF-8 | `Set-Content -Encoding UTF8` пишет BOM в 5.1; для `VERSION` / fingerprint — ASCII/`utf8NoBOM` только на pwsh 7+; на 5.1 — ASCII или ручной `UTF8Encoding($false)` |
| Progress / HTTP | Уже используемый `HttpWebRequest` + Range — сохранить |
| Compress-Archive | Path limits; для logic предпочтительно .NET `ZipFile` с теми же slip-checks |
| Get-FileHash | Доступен в 5.1 — OK для sha256 файлов |
| Сообщения | Писать через `Write-Host` / `Write-Warning`, не полагаться на ANSI |
| Тесты CI | Job `powershell-tests` гоняет **pwsh на Ubuntu** — это не 5.1. Реальные 5.1-баги ловятся только на Windows agent / машине заказчика |

## 16. Открытые вопросы → принятые решения (Разработчик, 2026-12-07)

Рекомендации Архитектора в отчёте явно не перечислялись по каждому Q; приняты встроенные рекомендации design + консервативный безопасный режим.

| ID | Вопрос | Решение | Статус |
|----|--------|---------|--------|
| **Q1** | Достаточно ли `(path, size)` fingerprint, или нужен выборочный sha256 критичных DLL? | Оставляем **path-size-v1** без выборочного sha256 DLL (компромисс §4.4; полный обход 1.5 ГБ отвергнут). | **принято** |
| **Q2** | Исключать ли `jazz_scribe` из fingerprint? | **Да, исключать** product overlay (`jazz_scribe` / dist-info / editable) как в §4.1. | **принято** |
| **Q3** | Копировать ли `logic-manifest.json` в install? | **Нет** — только в zip (меньше лишних файлов в корне установки; аудит по backup/zip). | **принято** |
| **Q4** | Политика `.update-backup-*` | **Оставлять пользователю** после успеха (не авто-удалять). | **принято** |
| **Q5** | Автовыбор `base_version` | Предпочтительно база с **тем же fingerprint**; в packager: `-LogicBaseVersion` / VERSION из `-LogicBaseDir`, иначе предыдущий git tag (проверка drift fingerprint — задача DevOps O4). | **принято** |
| **Q6** | Пустой delta | **Не публиковать** logic-asset (exit 2 у `build_logic_package.py`); `auto` уйдёт в full. | **принято** |
| **Q7** | Лимит размера logic-zip | **Hard fail > 32 МиБ** (`verify_logic_zip` / сборка). | **принято** |
| **Q8** | Exit code `5` | **Да** — несовместимый logic при `-Mode logic` (документировано в updater). | **принято** |
| **Q9** | Logic при смене fingerprint-линейки | **Всегда требовать full**; updater пишет RU-сообщение и при `auto` переходит на full, при `-Mode logic` — exit 5. | **принято** |

## 17. Что нельзя проверить без Windows PowerShell 5.1

Следующее **нельзя** честно считать проверенным только по Linux `pwsh` CI:

1. Поведение BOM/`Set-Content -Encoding UTF8` при записи `VERSION` / marker JSON на 5.1.
2. `HttpWebRequest` Range resume + корпоративный прокси на 5.1 при скачивании full/logic.
3. ReparsePoint / symlink edge cases NTFS при extract/apply.
4. Реальный end-to-end: установка full → logic с GitHub Release → `--version` / `--self-check` / `doctor` на пользовательской Windows без admin.
5. Время обхода fingerprint на холодном диске с ~1.5 ГБ мелких файлов site-packages.
6. Блокировки файлов антивирусом во время atomic apply (retry/backoff политика — уточнить при реализации, если всплывёт).

В отчётах ролей писать явно: «прогнано на pwsh7/Linux» vs «прогнано на Windows PowerShell 5.1».

## 18. Критерии готовности реализации (Definition of Done)

1. Один тег релиза отдаёт full + logic (+ checksums).
2. `-Mode auto` на совместимой установке качает logic ≪ full.
3. Чужой fingerprint → отказ logic; `auto` уходит в full.
4. Сбой mid-apply → дерево logic-файлов = pre-update; marker обработан.
5. Full-путь и preserve user data — регресс-тесты зелёные.
6. Документ оператора `docs/runbook/release-channels-ru.md` опубликован в том же или follow-up PR.
7. Непроверенное на 5.1 не выдаётся за проверенное.

---

*Конец design note. Реализация — по задачам §14; этот файл не меняет версию продукта.*
