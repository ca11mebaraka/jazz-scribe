[![Release](https://github.com/ca11mebaraka/jazz-scribe/actions/workflows/release.yml/badge.svg)](https://github.com/ca11mebaraka/jazz-scribe/actions/workflows/release.yml)

# jazz-scribe

`jazz-scribe` — бот-участник **SaluteJazz**, который:

1. подключается к комнате как видимый участник;
2. ведёт раздельную транскрибацию речи по участникам на CPU;
3. сохраняет локальные артефакты встречи;
4. по итогам строит протокол через локальный или явно разрешённый облачный LLM.

> Текущий пакет: **v0.1.35** (два канала релизов: полный zip и logic-пакет ~0.4 MB, live). Тег `v0.1.35` ставить только после зелёного dry-run с `main`.

## Быстрый старт: Windows 10/11 без прав администратора

1. Скачайте `jazz-scribe-0.1.27-win-x64.zip` из release/CI и распакуйте в каталог пользователя, например `%USERPROFILE%\Apps\jazz-scribe\`.
2. Не используйте `Program Files`, не запускайте установщик и не меняйте machine PATH: дистрибутив портативный.
3. Скопируйте [`.env.example`](.env.example) в `.env` рядом с `jazz-scribe.cmd`.
4. Заполните **только локально**:
   - `JAZZ_SDK_KEY` — ключ SaluteJazz Studio;
   - `JAZZ_ROOM_ID` / `JAZZ_ROOM_PASSWORD` или `JAZZ_ROOM_URL` — только для живой комнаты;
   - `JAZZ_LLM_API_KEY` — только если используете облачный LLM.
5. Выполните диагностику:

```bat
jazz-scribe.cmd doctor
REM узкая дымовая проверка portable-раскладки:
jazz-scribe.cmd --self-check
```

`doctor` включает self-check плюс диск/ffmpeg/секреты (set/missing, без значений). В self-check/doctor для portable zip должны быть строки `asr-whisper` и `asr-gigaam`.

6. При необходимости подготовьте модели (веса не в zip):

```bat
jazz-scribe.cmd --fetch-models --profile balanced
```

Первый RU `live` / `selftest --mode live` при `asr=auto` скачает **GigaAM v2_rnnt (~449 МиБ)**; если GigaAM недоступен — fallback на Whisper `medium` с понятным сообщением в консоли.

7. Пробный запуск без живой комнаты (mock → расшифровка → протокол):

```bat
jazz-scribe.cmd simulate --asr mock --meeting-id first-mock
jazz-scribe.cmd protocol meetings\first-mock
jazz-scribe.cmd meetings list
```

Готовый сценарий: [`examples/mock-first-meeting/`](examples/mock-first-meeting/).  
Полное пошаговое руководство: [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md).  
Перед живой конференцией (5 мин): [`docs/live-operator-runbook-ru.md`](docs/live-operator-runbook-ru.md) — команда входа **`live`** (не `join`).  
Полные таблицы опций CLI: [`docs/cli-options-ru.md`](docs/cli-options-ru.md) / [`docs/cli-options-en.md`](docs/cli-options-en.md); пояснения без запуска: `jazz-scribe.cmd --explain` / `--lang en`.

## Что лежит в архиве

- `jazz-scribe.cmd` — основной launcher без admin/UAC;
- `runtime/python`, `runtime/node` — встроенные рантаймы;
- `bridge/` — JS-мост для SaluteJazz Web SDK;
- `models/` — локальные веса/манифесты;
- `meetings/` — результаты встреч;
- `logs/` — локальные логи.

## ASR-профили

Дефолт продукта: **`asr=auto`**. Для `ru` — **GigaAM `v2_rnnt`**, если установлен `[asr-gigaam]` (входит в portable zip v0.1.21+); иначе Whisper. Для non-RU — Whisper первым.

Профили (`fast` / `balanced` / `quality`):

| Профиль | GigaAM (RU auto) | Whisper fallback | RAM (ориентир) |
|---------|------------------|------------------|----------------|
| `fast` | `v2_ctc` | `small` | ~1.5–2 ГБ |
| `balanced` | `v2_rnnt` (~449 МиБ download) | `medium` | ~2–3 ГБ |
| `quality` | `v2_rnnt` | `large-v3-turbo` (~5 ГБ) | до ~5 ГБ |

На SOVA RuDevices Whisper `large-v3-turbo` хуже `medium` по WER — поэтому default Whisper-путь = `medium`. Slim zip **без весов**; первый RU-запуск качает GigaAM ≈449 МиБ.

Примеры:

```bat
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd live
jazz-scribe.cmd selftest --mode live
jazz-scribe.cmd serve-ingest --asr auto --asr-profile fast
jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced --asr-low-memory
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

## Ограничения релиза v0.1.35

- Тег нужно ставить только с актуального зелёного `main`; release workflow откажется публиковать релиз, если тег указывает не на HEAD `main`.
- Portable zip включает Python-зависимости GigaAM (CPU torch) + Whisper; **веса моделей не в zip** — первый RU-запуск скачивает GigaAM ~449 МиБ.
- Whisper `quality` / явный `--asr-model large-v3-turbo` требуют ~5 ГБ RAM; default Whisper-fallback (`balanced`→`medium`) легче. При нехватке памяти: `--asr-low-memory` или `fast`.
- Секреты допускаются только через локальный `.env`, переменные окружения или Cursor Secrets.
- История встреч и локальные логи остаются на диске пользователя, пока он не очистит их вручную или через `meetings purge`.

## Обновление portable-сборки

Скрипт без admin-прав: [`scripts/update-jazz-scribe.cmd`](scripts/update-jazz-scribe.cmd) (логика в `.ps1`). Скачивает `jazz-scribe-*-win-x64.zip` из GitHub Releases, проверяет размер/SHA256 при наличии, сохраняет `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`. Подробности: [`docs/runbook/update-windows-ru.md`](docs/runbook/update-windows-ru.md).

```bat
scripts\update-jazz-scribe.cmd
scripts\update-jazz-scribe.cmd -DryRun
scripts\update-jazz-scribe.cmd -InstallDir "%USERPROFILE%\Apps\jazz-scribe"
```

## Документация

| Раздел | Содержание |
|--------|------------|
| [`docs/README.md`](docs/README.md) | Оглавление документации |
| [`docs/architecture/README.md`](docs/architecture/README.md) | Архитектура (компоненты, потоки, eval/release) |
| [`docs/live-operator-runbook-ru.md`](docs/live-operator-runbook-ru.md) | Памятка оператора на лайве (5 мин, Windows) |
| [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md) | Пользовательское руководство на русском |
| [`docs/cli-reference-ru.md`](docs/cli-reference-ru.md) | CLI-справочник (сверка с `--help`) |
| [`docs/runbook/troubleshooting-ru.md`](docs/runbook/troubleshooting-ru.md) | Типовые ошибки (ENOENT, RAM, cp1252, …) |
| [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md) | Портативная упаковка и эксплуатация на Windows |
| [`docs/runbook/update-windows-ru.md`](docs/runbook/update-windows-ru.md) | Обновление portable zip с GitHub Releases |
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
