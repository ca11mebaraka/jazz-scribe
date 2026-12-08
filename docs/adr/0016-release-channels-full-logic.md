# ADR-0016: Каналы релизов full и logic

- Status: accepted
- Date: 2026-12-08
- Deciders: заказчик (Ник Мелихов), роли packaging / update / release / docs
- Tags: packaging, release, windows, update

## Context and Problem Statement

Portable-релиз jazz-scribe — один большой zip. По заметкам к релизу **0.1.27** / design note:

- полный архив ≈ **381 MB**;
- в распакованном виде рантаймы доминируют: `runtime/python` ≈ **1467 MB**, `runtime/node` ≈ **94 MB**;
- код продукта ≈ **2.6 MB**;
- design note оценивает долю рантаймов как **~98 %** объёма.

Любое исправление логики заставляло пользователя скачивать полный zip (~сотни МБ), хотя рантайм не менялся. Нужен лёгкий канал обновления поверх совместимой установки, без ломки текущего full-пути первой установки.

Цифры взяты из `docs/release-notes/v0.1.27-ru.md` и `docs/design/release-channels-ru.md` (не из отдельного повторного замера на этой машине).

## Decision Drivers

- Обновление логики должно укладываться в единицы МБ, когда рантайм совместим.
- Updater на чистой Windows опирается на PowerShell **без** внешних зависимостей (`#Requires -Version 5.1` в `scripts/update-jazz-scribe.ps1`).
- Совместимость logic ↔ установка должна отсекать «чужой» / сменившийся рантайм **до** записи в install.
- Полный sha256 по ~1.5 ГБ файлов рантайма на каждой проверке обновления и в CI неприемлем по стоимости CPU/IO.
- Constraint: Windows 10/11 без admin rights; секреты не в argv; публичный репозиторий.
- Constraint: в проекте **нет** Authenticode / `signtool` — целостность артефактов релиза проверяется SHA256 файла zip (`*.sha256`, `SHA256SUMS`), не подписью кода.

## Considered Options

1. Всегда только полный пакет (status quo).
2. Diff файлов / sparse-delta без явного контракта рантайма.
3. Отдельный менеджер пакетов (winget / scoop / MSI).
4. Два артефакта одного тега + отпечаток рантайма `path-size-v1` + порог совместимости (manifest `base_version` / schema) — **выбрано**.

## Decision Outcome

Chosen option: **"два артефакта + path-size-v1 + порог совместимости"**, because это закрывает стоимость загрузки при неизменном рантайме, сохраняет привычный full-zip для первой установки и смены рантайма, и даёт проверяемый отказ logic без обхода 1.5 ГБ содержимого.

### Артефакты одного тега

| Канал | Имя актива | Назначение |
|-------|------------|------------|
| **full** | `jazz-scribe-<ver>-win-x64.zip` | Первая установка и смена рантайма |
| **logic** | `jazz-scribe-<ver>-win-x64-logic.zip` | Обновление только логики (~2–3 MB) поверх совместимой установки |

Имена и выбор канала: `AssetRegex` / `LogicAssetRegex` / `Resolve-UpdateChannel` / `-Mode auto|full|logic` в `scripts/update-jazz-scribe.ps1`. Сборка: `scripts/package-windows.ps1 -PackageKind both` (+ logic-base), публикация — `.github/workflows/release.yml`.

### Отпечаток рантайма `path-size-v1`

Алгоритм в `scripts/runtime_fingerprint.py` и зеркало `scripts/runtime_fingerprint.ps1`:

- обход файлов под `runtime/python/**` и `runtime/node/**` (с исключением product overlay `jazz_scribe`);
- пары `(normalized_path, size)`; сортировка ordinal по lowercase path; SHA-256 от UTF-8 сериализации;
- канон записи: `runtime_fingerprint_algo: "path-size-v1"`, значение `sha256:<hex>`;
- в full-zip — файл `RUNTIME_FINGERPRINT`; в logic — поле манифеста `runtime_fingerprint`.

### Почему не sha256 содержимого ~1.5 ГБ

Полный хеш каждого файла рантайма удорожает и сборку/verify, и каждую проверку обновления на машине пользователя. `path-size-v1` ловит добавление/удаление файлов и смену размера (типичная смена pin'ов Python/Node/torch), но **не** ловит подмену содержимого при том же path и size.

### Почему same-size подмена приемлема как остаточный риск

- Рантайм в portable-раскладке ставится из полного архива релиза и не предполагается ручное редактирование DLL/wheel «на месте».
- Защита от подмены **архива** при загрузке — сверка размера и SHA256 актива (коды выхода updater: 3 при mismatch); это хеш zip-файла, **не** Authenticode-подпись бинарей. Подписи Authenticode в проекте нет — утверждать «подписанный архив» нельзя.
- Цель fingerprint — отсечь logic поверх **другой линейки** рантайма, а не заменить антивирус / code signing.
- Остаточный риск same-size attack зафиксирован в design note как принятый компромисс schema 1.

### Порог совместимости и поведение updater

Logic применим только если schema, `base_version`, целевая версия и `runtime_fingerprint` совместимы (`Test-LogicManifestCompatible` в updater).

- `-Mode auto` (default): кандидат logic → при несовместимости **fallback на full** (exit 5 не возвращается).
- `-Mode logic`: при несовпадении отпечатка / schema / base — **exit 5**, без silent fallback.
- `-Mode full`: только полный zip.
- `-LogicZip`: локальный `*-win-x64-logic.zip` только с `-Mode logic` / `logic-chain` (офлайн / QA; GitHub API пропускается). Несколько zip или каталог — для цепочки.
- **Дополнение (цепочка):** `-AllowChain` или `-Mode logic-chain` — если `installed < base_version` цели, updater строит план по метаданным (GitHub Releases API или локальные манифесты) **до** скачивания zip и применяет до `MaxLogicChainSteps` (3) шагов подряд. Gate на каждом шаге; при сбое — обратный откат всех step-backup к состоянию до цепочки. Длиннее лимита / дырка в промежуточных — отказ с предложением `-Mode full`, без загрузки. Design: [`docs/design/logic-update-chain-ru.md`](../design/logic-update-chain-ru.md).

### Гейт O4 на релизе

`scripts/gate_logic_fingerprint.py` (шаг «Gate logic fingerprint vs base (O4)» в `release.yml`) сравнивает path-size-v1 **текущего full-zip** с **base full-zip** одним и тем же обходом записей zip. При drift — **exit 1**, джоба падает (после 0.1.28 нет тихого удаления logic с зелёным CI). Без base — logic публикуется as-is с warning.

### Consequences

- Good: при совместимом рантайме обновление качает ~0.4–3 MB вместо ~380 MB; full-путь первой установки сохранён.
- Good: атомарное применение logic (staging, sha256 каждого файла из манифеста, бэкап `.update-backup-*`, откат при сбое, маркер `.update-in-progress.json`, защита path traversal) — см. updater.
- Good: чужой / сменившийся отпечаток → отказ logic (или auto→full); пользователь не получает «полуобновление» на чужом рантайме.
- Bad: same-size подмена файла рантайма path-size-v1 не видит.
- Bad / Neutral: смена pin'ов рантайма → новый fingerprint → logic с прежней базы не публикуется/не применяется → все уходят в full (ожидаемо).
- Neutral: PowerShell 5.1 заявлен скриптом (`#Requires -Version 5.1`); отдельная верификация на встроенном Windows PowerShell 5.1 в этой среде **не выполнялась** (раннер/агент без PS 5.1).

## Pros and Cons of the Options

### Option 1 — всегда полный пакет

- Good: один артефакт, простая умственная модель.
- Bad: каждое исправление логики = сотни МБ загрузки.
- Neutral: уже работало до 0.1.27.

### Option 2 — diff файлов без fingerprint-контракта

- Good: потенциально ещё меньше размер.
- Bad: легко применить delta к несовместимому рантайму; сложнее отладка и verify.
- Bad: без явного порога совместимости риск «тихих» поломок выше.

### Option 3 — отдельный менеджер пакетов

- Good: привычные каналы IT (winget/scoop).
- Bad: не закрывает no-admin portable zip как основной дистрибутив; отдельный контур поддержки.
- Neutral: может быть follow-up, не замена текущего portable.

### Option 4 — full + logic + path-size-v1 (выбрано)

- Good: см. Decision Outcome.
- Bad: два артефакта и контракт манифеста усложняют release/verify.
- Bad: остаточный same-size риск (принят).

## Links

- Design: [`docs/design/release-channels-ru.md`](../design/release-channels-ru.md)
- Runbook: [`docs/runbook/release-channels-ru.md`](../runbook/release-channels-ru.md)
- Updater: `scripts/update-jazz-scribe.ps1`
- Fingerprint: `scripts/runtime_fingerprint.py`, `scripts/runtime_fingerprint.ps1`
- Packager: `scripts/package-windows.ps1`
- O4 gate: `scripts/gate_logic_fingerprint.py`, `.github/workflows/release.yml`
- Related ADR: [0004](0004-windows-portable-packaging.md)
- Release notes: `docs/release-notes/v0.1.27-ru.md`, `docs/release-notes/v0.1.28-ru.md`
