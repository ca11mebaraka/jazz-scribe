# jazz-scribe

Бот-участник видеоконференции **SaluteJazz**: отдельно транскрибирует речь каждого участника (ASR на CPU) и по итогам встречи формирует протокол — резюме, решения и договорённости — через настраиваемый LLM.

> Статус: **1.0.0** — M0–M5 (portable zip, retention, reconnect, load-sim). Живой join (#4): комната подключена; live ASR — follow-up #16 (silent PCM).

## Быстрый старт (Windows 10/11, без прав администратора)

1. Скачайте артефакт CI / релизный `jazz-scribe-<ver>-win-x64.zip` (или соберите `pwsh ./scripts/package-windows.ps1`) и распакуйте в каталог пользователя — **без** установщика и UAC, не в `Program Files`.
2. Рядом с `jazz-scribe.cmd` лежат `runtime/python`, `runtime/node` (и при полной сборке Chromium) — системный Python/Node не нужны.
3. Скопируйте [`.env.example`](.env.example) → `.env` и задайте **`JAZZ_SDK_KEY`** и при живом join — `JAZZ_ROOM_ID` / `JAZZ_ROOM_PASSWORD` **только локально** (или Cursor Secrets). Не в чат и не в git.
4. Проверка: `jazz-scribe.cmd --self-check`. Модели: `jazz-scribe.cmd --fetch-models --profile balanced` (или offline pack в `models/`).
5. Мок: `jazz-scribe.cmd simulate --asr mock`. Нагрузка: `jazz-scribe.cmd load-sim --speakers 4`. Очистка: `jazz-scribe.cmd meetings purge --older-than-days 30 --yes`. После встречи — `meetings/<id>/transcript.md` и `protocol.md`.

Релизный zip: CI package job / tag `v1.0.0` → `jazz-scribe-1.0.0-win-x64.zip`. Подробности: [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md), [`docs/runbook/`](docs/runbook/README.md). Конфиг: [`docs/config/`](docs/config/README.md).

## Приватность

- Бот **виден** в комнате (имя по умолчанию явно указывает на протоколирование). Скрытая запись не допускается.
- Аудио, транскрипты и протоколы хранятся **только локально** на машине пользователя.
- Срок хранения и удаление описаны в [`docs/privacy.md`](docs/privacy.md).

## Документация

| Раздел | Содержание |
|--------|------------|
| [`docs/architecture/`](docs/architecture/README.md) | C4 (контекст, контейнеры, компоненты, потоки) |
| [`docs/adr/`](docs/adr/README.md) | Архитектурные решения (MADR) |
| [`docs/testing.md`](docs/testing.md) | Стратегия тестов |
| [`docs/backlog.md`](docs/backlog.md) | Доска задач (Markdown) + GitHub Issues — без Projects |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Процесс, трекер (Issues + backlog), Definition of Done |

## Разработка

Требуется Python ≥ 3.11 (CI — 3.12 на `windows-latest`).

```bat
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Лицензия

MIT — см. [`LICENSE`](LICENSE).
