# Обновление portable-сборки на Windows

Скрипт `scripts/update-jazz-scribe.ps1` (обёртка `scripts/update-jazz-scribe.cmd`) скачивает последний релиз `jazz-scribe-<версия>-win-x64.zip` из GitHub Releases и аккуратно ставит его поверх текущей установки **без прав администратора**.

## Быстрый запуск

Из каталога с установкой (где лежит `jazz-scribe.cmd`) или из клона репозитория:

```bat
scripts\update-jazz-scribe.cmd
```

Двойной клик по `update-jazz-scribe.cmd` тоже работает: окно не закроется сразу после сообщения.

Через PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\update-jazz-scribe.ps1
```

## Что делает скрипт

1. Определяет каталог установки (`-InstallDir`, иначе текущий каталог с `jazz-scribe.cmd`, иначе `.\jazz-scribe`).
2. Читает установленную версию из файла `VERSION` или через `runtime\python\python.exe` (`jazz_scribe.__version__`).
3. Запрашивает релиз через GitHub API (`releases/latest` или список релизов).
4. Показывает установленную и новую версию; при совпадении выходит с кодом `0` (нужен `-Force` для переустановки).
5. Скачивает zip с прогрессом, докачкой и повторами (таймаут до 2 часов — важно для больших архивов с GigaAM).
6. Проверяет размер; SHA256 — если GitHub отдал `digest` у актива или к релизу приложен checksum-файл.
7. Распаковывает во временный каталог и копирует файлы поверх установки.
8. **Не трогает** пользовательские данные: `models/`, `meetings/`, `logs/`, `runtime/browser`, `runtime/ollama`, `.env`, локальные конфиги, **`config\asr_glossary.toml`** (правки пользователя). Builtin packs в `config\glossaries\` **обновляются** из zip.
9. После копирования **удаляет orphan-файлы** под managed-корнями (`runtime\python`, `runtime\node`, `bridge`, `scripts`, `docs`, `prompts`, `packaging`, `requirements`), которых нет в новом zip — иначе merge оставляет мусор (например обломки numpy 2.x после pin на 1.26.x → `Failed to initialize NumPy` / `_signature_descriptor`). Удалённые файлы лежат в `.update-backup-*` (`Action=will_delete`) и восстанавливаются при откате.
10. Перед заменой/удалением кладёт резервную копию в `.update-backup-<дата>/`; при ошибке пытается откатить.
11. Пишет `VERSION` в корень установки.

Типовой кейс «обновление поверх старой папки» обслуживает сам updater — **не** требуется чистая установка с нуля из‑за orphan site-packages.

## Параметры

| Параметр | Назначение |
|----------|------------|
| `-InstallDir <путь>` | Каталог установки |
| `-Version <версия>` | Конкретная версия (`0.1.20` или `v0.1.20`) |
| `-Force` | Переустановить даже при той же / более новой версии |
| `-DryRun` | План без записи в install; при кандидате logic скачивает logic-zip для проверки совместимости |
| `-KeepZip` | Оставить zip в каталоге установки |
| `-Prerelease` | Учитывать pre-release при выборе «последнего» |
| `-Mode auto\|full\|logic\|logic-chain` | Канал обновления (по умолчанию `auto`) — см. [`release-channels-ru.md`](release-channels-ru.md). `logic-chain` ≡ `logic` + `-AllowChain` |
| `-AllowChain` | Цепочка logic-пакетов, если установленная версия старше `base_version` цели (лимит **3** шага). План по метаданным до загрузки zip |
| `-LogicZip` | Локальный `*-win-x64-logic.zip` (только с `logic` / `logic-chain`). Несколько путей через `;` или массив; каталог — все logic-zip внутри |

Примеры:

```bat
scripts\update-jazz-scribe.cmd -DryRun
scripts\update-jazz-scribe.cmd -InstallDir "%USERPROFILE%\Apps\jazz-scribe"
scripts\update-jazz-scribe.cmd -Version 0.1.20 -Force
scripts\update-jazz-scribe.cmd -Prerelease -KeepZip
scripts\update-jazz-scribe.cmd -Mode logic -Version 0.1.27
scripts\update-jazz-scribe.cmd -Mode logic -AllowChain -Version 0.1.29
scripts\update-jazz-scribe.cmd -Mode logic-chain -LogicZip C:\zips\0.1.28-logic.zip;C:\zips\0.1.29-logic.zip
```

### Цепочка logic (`-AllowChain` / `-Mode logic-chain`)

Когда цель (например 0.1.29) требует `base_version` 0.1.28, а установлена 0.1.27, одиночный logic отказывает с кодом **5** — это правильно (`deleted[]` рассчитан на конкретную базу). С `-AllowChain` updater:

1. Строит план **до скачивания** zip: онлайн — список релизов GitHub + наличие logic-активов; офлайн — `logic-manifest.json` из переданных `-LogicZip`.
2. Печатает число шагов, версии и суммарный размер.
3. На каждом шаге тот же gate (fingerprint / `base_version` / sha256).
4. При сбое любого шага откатывает **к состоянию до начала цепочки** (обратный проход по `.update-backup-*`; маркер `.update-in-progress.json` с `mode=logic-chain`).
5. Если шагов больше 3 или нет промежуточных logic — отказ с предложением `-Mode full`, **без** загрузки zip.

Подробнее: [`docs/design/logic-update-chain-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/logic-update-chain-ru.md).

## Приватный репозиторий

Токен **только** из переменных окружения `GITHUB_TOKEN` или `GH_TOKEN` (не из аргументов и не из файлов репозитория). Для публичного репо токен не нужен.

```bat
set GITHUB_TOKEN=ghp_...
scripts\update-jazz-scribe.cmd
```

Не коммитьте токен и не кладите его в `.env` приложения (это другой секрет).

## Коды выхода

| Код | Значение |
|-----|----------|
| `0` | Успех (обновлено или уже актуальная версия) |
| `1` | Ошибка аргументов / общая |
| `2` | Сеть / GitHub API |
| `3` | Несовпадение размера или SHA256 |
| `4` | Ошибка распаковки / установки / отката |
| `5` | Несовместимый logic при `-Mode logic` (fingerprint / schema / base_version / недостижимая или слишком длинная цепочка) |

Каналы full/logic, откат и FAQ: [`release-channels-ru.md`](release-channels-ru.md).

## Замечания

- Скрипт рассчитан на встроенный Windows PowerShell **5.1+** (подойдёт и `pwsh` 7+).
- Модели в `models/` не удаляются и не перезаписываются из zip (slim-релиз обычно без весов; с GigaAM в архиве пользовательские/скачанные модели всё равно сохраняются).
- Начиная со сборок после v0.1.21 скрипт кладётся в portable zip (`scripts/`). Для уже установленных zip без него скопируйте `scripts/update-jazz-scribe.*` из репозитория один раз.
- После обновления: `jazz-scribe.cmd doctor` (или хотя бы `--self-check`), затем smoke `examples\mock-first-meeting\run.cmd` / `simulate --asr mock`.
- **0.1.22–0.1.29:** если updater падает с ошибкой про `}` и «кракозябрами» — это UTF-8 без BOM. Штатный скрипт на этих версиях не запустить; обход: распаковать полный zip **0.1.31** поверх установки — см. [`update-from-0.1.27-bom-ru.md`](update-from-0.1.27-bom-ru.md).
- **0.1.30 / 0.1.31 — logic падает на `.env.example` или предупреждение про `runtime_fingerprint.ps1`:** в этих сборках штатный updater не умел безопасно распаковать dotfile из logic-zip, а twin-скрипт fingerprint не входил в portable `scripts/`. Logic-пакет **не** доставит исправление сам: старый updater падает на распаковке *до* замены `scripts/`. Один раз распакуйте **полный** zip следующего релиза (после этого фикса) **поверх** папки установки (не удаляя её) — сохранятся `.env`, `meetings\`, веса в `models\`. Либо вручную скопируйте из full-zip только `scripts\update-jazz-scribe.ps1`, `scripts\update-jazz-scribe.cmd` и `scripts\runtime_fingerprint.ps1`, затем снова `scripts\update-jazz-scribe.cmd`. Подробности: [`docs/design/logic-env-example-fingerprint-archive-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/logic-env-example-fingerprint-archive-ru.md).
