# jazz-scribe

`jazz-scribe` — бот-участник **SaluteJazz**, который:

1. подключается к комнате как видимый участник;
2. ведёт раздельную транскрибацию речи по участникам на CPU;
3. сохраняет локальные артефакты встречи;
4. по итогам строит протокол через локальный или явно разрешённый облачный LLM.

> Текущий патч-релиз: **v0.1.16** (UTF-8 pipe drain + early dual-join result; поверх v0.1.15 timeout). Тег только с зелёного `main`.

## Быстрый старт: Windows 10/11 без прав администратора

1. Скачайте `jazz-scribe-0.1.16-win-x64.zip` из release/CI и распакуйте в каталог пользователя, например `%USERPROFILE%\Apps\jazz-scribe\`.
2. Не используйте `Program Files`, не запускайте установщик и не меняйте machine PATH: дистрибутив портативный.
3. Скопируйте [`.env.example`](.env.example) в `.env` рядом с `jazz-scribe.cmd`.
4. Заполните **только локально**:
   - `JAZZ_SDK_KEY` — ключ SaluteJazz Studio;
   - `JAZZ_ROOM_ID` / `JAZZ_ROOM_PASSWORD` или `JAZZ_ROOM_URL` — только для живой комнаты;
   - `JAZZ_LLM_API_KEY` — только если используете облачный LLM.
5. Выполните самопроверку:

```bat
jazz-scribe.cmd --self-check
```

6. При необходимости подготовьте модели:

```bat
jazz-scribe.cmd --fetch-models --profile balanced
```

7. Пробный запуск без живой комнаты:

```bat
jazz-scribe.cmd simulate --asr mock
```

Полное пошаговое руководство: [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md).

## Что лежит в архиве

- `jazz-scribe.cmd` — основной launcher без admin/UAC;
- `runtime/python`, `runtime/node` — встроенные рантаймы;
- `bridge/` — JS-мост для SaluteJazz Web SDK;
- `models/` — локальные веса/манифесты;
- `meetings/` — результаты встреч;
- `logs/` — локальные логи.

## ASR-профили

Поддерживаются профили `fast`, `balanced`, `quality` (faster-whisper int8):

- `fast` → `small` (~1.5 ГБ RAM) — запас по realtime / слабый CPU.
- `balanced` / `quality` → `large-v3-turbo` (~5 ГБ RAM) — лучшее качество по бенчмарку; при нехватке памяти — автооткат или `--asr-low-memory`.
- Slim zip без весов; `--fetch-models --profile balanced` добавляет ≈1.7 ГБ на диск.

Примеры:

```bat
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd serve-ingest --asr auto --asr-profile fast
jazz-scribe.cmd serve-ingest --asr faster_whisper --asr-profile balanced --asr-low-memory
jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced
```

## Настройка LLM

### Вариант 1: локальный LLM

Рекомендуемый и более приватный режим — локальный OpenAI-compatible endpoint на `localhost` (например, Ollama / LM Studio / llama.cpp server).

- По умолчанию облако выключено.
- Если endpoint доступен локально, используйте `provider=openai_compatible`.
- Если LLM не нужен, оставьте `provider=none`.

### Вариант 2: GigaChat или другой облачный endpoint

Облачный провайдер разрешён только как **явный opt-in**:

- укажите credentials в локальном env/Secrets;
- включите `allow_cloud`;
- убедитесь, что политика организации допускает отправку текста транскрипта во внешний API.

Подробности: [`docs/config/README.md`](docs/config/README.md), [`docs/privacy.md`](docs/privacy.md).

## Где лежат результаты

После встречи артефакты пишутся **локально** в `meetings/<meeting-id>/`:

- `participants.json`
- `events.jsonl`
- `transcript.jsonl`
- `transcript.md`
- `protocol.json`
- `protocol.md`
- `run_meta.json`

Удаление старых результатов:

```bat
jazz-scribe.cmd meetings list
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
```

На POSIX-системах новые артефакты встреч создаются с owner-only правами; на Windows проект остаётся в рамках пользовательского профиля без admin-прав.

## Этика, уведомление участников и ограничения

- Бот **не скрывается**: отображаемое имя по умолчанию — `Протоколист (запись)`.
- Перед записью/транскрибацией организатор должен предупредить участников и проверить внутренние правила компании.
- Скрытая запись не поддерживается.
- Проект использует **официальный SaluteJazz Web SDK**; UI scraping и обход ToS не входят в поддерживаемые сценарии.
- В типах SDK есть bot-related сущности, но `createSdkToken` не предоставляет отдельный bot flag, поэтому участники видят display name, а не специальный системный статус бота.

## Ограничения релиза v0.1.16

- Тег `v0.1.16` нужно ставить только с актуального зелёного `main`; release workflow дополнительно откажется публиковать релиз, если тег указывает не на HEAD `main`.
- Для живой комнаты: `jazz-scribe.cmd live` — **v0.1.14+** (реальная смена display name). Live selftest: **v0.1.16+** (UTF-8 pipe drain + early result file; v0.1.15 — timeout dual-join).
- `balanced`/`quality` требуют около **5 ГБ** свободной RAM под `large-v3-turbo`; иначе используйте `--asr-low-memory` или профиль `fast`.
- Секреты допускаются только через локальный `.env`, переменные окружения или Cursor Secrets.
- История встреч и локальные логи остаются на диске пользователя, пока он не очистит их вручную или через `meetings purge`.

## Документация

| Раздел | Содержание |
|--------|------------|
| [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md) | Пользовательское руководство на русском |
| [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md) | Портативная упаковка и эксплуатация на Windows |
| [`docs/privacy.md`](docs/privacy.md) | Приватность, retention, правила обращения с секретами |
| [`docs/config/README.md`](docs/config/README.md) | Настройка комнаты, ASR, LLM и хранения |
| [`docs/backlog.md`](docs/backlog.md) | Текущее состояние задач и блокеров релиза |
| [`docs/adr/`](docs/adr/README.md) | Архитектурные решения |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Процесс разработки и Definition of Done |

## Разработка

Требуется Python 3.11+ и Node.js 20+ для работы из исходников.

```bat
python -m pip install -e ".[dev]"
python -m pytest -q
cd bridge && npm ci && npm test
```

## Лицензия

MIT — см. [`LICENSE`](LICENSE).
