# Дизайн: цепочка logic-обновлений

Дата: 2026-12-08 (Europe/Moscow).  
Статус: **design → implement** (ветка `cursor/logic-update-chain`).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Связанные: [`release-channels-ru.md`](release-channels-ru.md), ADR-0016, `scripts/update-jazz-scribe.ps1`, [`../runbook/update-windows-ru.md`](../runbook/update-windows-ru.md).

## 1. Проблема

Logic-пакет версии `V` рассчитан на установку с `installed >= base_version` (обычно предыдущий тег). Пример: `0.1.29` имеет `base_version=0.1.28`; на `0.1.27` gate отвечает «установленная 0.1.27 < base_version 0.1.28», EXIT=5.

Отказ **корректен**: `deleted[]` у `0.1.29` удаляет `jazz_scribe-0.1.28.dist-info/*`, которых на `0.1.27` нет. Проверку `base_version` снимать нельзя. Пользователю сейчас нужны два ручных шага (`27→28`, затем `28→29`), хотя `runtime_fingerprint` одинаков (`dcf2082b…`).

## 2. Выбор A vs B

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| **A. Цепочка в updater** | При `installed < base_version` и `-AllowChain` строить план `installed → … → target` из существующих logic-zip и применять последовательно | Без новых артефактов; gate на каждом шаге; не трогает `release.yml` / packager | Сложнее откат и маркер; лимит шагов |
| B. Составной пакет | Один zip «27→29» с объединённым delta | Один apply | Дублирование ассетов; менять release/packager; версии «между» всё равно нужны для других пользователей |

**Выбрано A.** Составной пакет (B) дублирует уже опубликованные delta и требует изменений release-контура (запрещены в этой задаче: `release.yml`, версия, CHANGELOG). Цепочка прозрачна: те же zip, те же gate (отпечаток, `base_version`, sha256), один UX-командный вызов.

## 3. Контракт CLI

- Флаг **`-AllowChain`**: разрешает построение и выполнение цепочки при `-Mode logic` (и при локальных `-LogicZip`).
- Алиас режима: **`-Mode logic-chain`** ≡ `-Mode logic -AllowChain` (удобство для операторов).
- Без `-AllowChain` поведение **не меняется**: `installed < base_version` → EXIT **5**.
- Режим `-Mode auto` по-прежнему при несовместимости уходит на **full** (цепочка не включается молча).

Константа: **`$script:MaxLogicChainSteps = 3`** (максимум logic-пакетов в одном плане). При большем разрыве — отказ с предложением `-Mode full`, **без загрузки** zip.

## 4. Метаданные и план ДО загрузки

Достижимость цели определяется **до скачивания** logic/full zip.

### 4.1. Онлайн (GitHub)

1. `Get-TargetRelease` для цели (как сейчас).
2. Список релизов через GitHub Releases API (`/releases?per_page=…`): для каждого тега — есть ли `*-win-x64-logic.zip`, **size** актива (метаданные API, не тело файла).
3. Кандидаты: версии `installed < v <= target` с logic-активом, сортировка semver.
4. План = эта последовательность (конвенция packager: `base_version` шага = предыдущая версия в цепочке, начиная с `installed`).
5. Если нет непрерывного набора кандидатов (дырка) или `steps > MaxLogicChainSteps` → EXIT 5, текст «разрыв / лимит; full быстрее и надёжнее», **ни одного** download zip.
6. После утверждения плана — скачивание и verify **по шагам**; на каждом шаге `Test-LogicManifestCompatible` (если конвенция packager нарушена — отказ + откат цепочки).

### 4.2. Офлайн

- `-LogicZip` принимает **один или несколько** путей (массив PowerShell / список через `;`).
- Опционально каталог: если путь — directory, берутся все `*-win-x64-logic.zip` внутри.
- Для каждого локального zip читается только `logic-manifest.json` через `ZipFile.OpenRead` (локальный I/O, не сеть).
- Строится ориентированный граф `base_version → version`; ищется путь `installed → target`.
- Нет пути / длиннее лимита → отказ **без apply** и без сетевых загрузок.

## 5. Выполнение и откат

1. Печать плана: число шагов, версии, суммарный размер (из метаданных size).
2. Маркер `.update-in-progress.json`:
   - `mode = "logic-chain"`;
   - `chain.from_version`, `chain.steps[]`, `chain.current_index`;
   - `chain.step_backups[]` — backup каждого завершённого/текущего шага;
   - `backup_root` — текущий шаг (совместимость с одношаговым repair).
3. Каждый шаг: staging → gate → `Invoke-LogicUpdate` (как сейчас).
4. При провале любого шага: **обратный откат** всех `step_backups` от последнего к первому → состояние **до начала цепочки**, не промежуточное. Затем снятие маркера (если откат успешен).
5. `Repair-IncompleteUpdate`: если `mode=logic-chain` и есть `step_backups` — тот же обратный откат.

Гарантия: последовательные per-step backup позволяют восстановить origin, потому что backup шага N хранит файлы **до** применения шага N (в т.ч. результат шага N−1); откат N затем N−1 … → исходное дерево logic-путей + VERSION.

## 6. Вывод (ASCII-дружественный)

Сообщения на русском, без Unicode-стрелок в критичных статусах (как в существующем updater). Пример:

```
Цепочка logic: 2 шага, суммарно ~0.8 МБ
  1/2: 0.1.27 -> 0.1.28
  2/2: 0.1.28 -> 0.1.29
```

При отказе по лимиту/дырке — явно предложить `-Mode full`.

## 7. Тесты (Pester)

Синтетические манифесты / малые zip в `tests/powershell/` (не 374 MB):

1. 0.1.27 → 0.1.29 при наличии 0.1.28 → 2 шага, VERSION=0.1.29.
2. 0.1.27 → 0.1.31 без промежуточных → отказ + предложение full, без download.
3. Провал 2-го шага → VERSION и файлы = 0.1.27.
4. Дрейф fingerprint на любом шаге → отказ до записи.
5. Разрыв > MaxLogicChainSteps → full-предложение без загрузки.

Существующие `LogicUpdate.Tests.ps1` не ломать.

## 8. Документация

- `docs/runbook/update-windows-ru.md`, `docs/cli-reference-ru.md` — `-AllowChain` / `logic-chain`, лимит, откат, коды.
- ADR-0016 — короткое дополнение (цепочка = следствие порога `base_version`, не новая схема манифеста).
- Отчёт приёмки: `docs/verification/logic-update-chain-ru.md`.
- Не менять: версию пакета, `CHANGELOG.md`, `docs/release-notes/`, `release.yml`.

## 9. Безопасность (чек до PR)

- Path traversal / protected paths — без ослабления существующих проверок `Invoke-LogicUpdate`.
- Подмена zip — по-прежнему size + sha256 до apply.
- Откат к origin, не к mid-chain.
- Маркер с `step_backups` не должен принимать `backup_root` вне InstallDir (существующий `Test-IsBackupRootSafe` на каждый путь).
