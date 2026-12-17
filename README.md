[![Release](https://github.com/ca11mebaraka/jazz-scribe/actions/workflows/release.yml/badge.svg)](https://github.com/ca11mebaraka/jazz-scribe/actions/workflows/release.yml)

# jazz-scribe

Локальный ИИ-протоколист для встреч в **SaluteJazz**: подключается как видимый участник, расшифровывает речь **по участникам** на вашем ПК и собирает протокол с решениями и задачами.

## Зачем и кому

- Экономит время на ручной расшифровке и саммари после созвона.
- Работает на Windows 10/11 **без прав администратора** (portable zip, без Program Files и UAC).
- Приватность: аудио и транскрипт остаются локально; **облачный LLM выключен по умолчанию**.
- Подходит организаторам и секретарям встреч, которым нужен протокол без установки «тяжёлого» софта в систему.

## Быстрый старт за 5 минут (Windows)

1. Скачайте `jazz-scribe-0.1.37-win-x64.zip` из [последнего релиза](https://github.com/ca11mebaraka/jazz-scribe/releases/latest) (или артефакта CI) и распакуйте, например в `%USERPROFILE%\Apps\jazz-scribe\`.
2. Скопируйте [`.env.example`](.env.example) → `.env` рядом с `jazz-scribe.cmd`. Заполните локально `JAZZ_SDK_KEY` и URL/пароль комнаты (значения не коммитьте и не присылайте в чат).
3. Самопроверка portable-раскладки и (при необходимости) загрузка моделей ASR (веса не в zip):

```bat
jazz-scribe.cmd --self-check
jazz-scribe.cmd --fetch-models --profile balanced
```

В отчёте self-check должны быть строки `asr-whisper` и `asr-gigaam`. Первый RU `live` при `asr=auto` иначе сам скачает GigaAM ≈449 МиБ.

4. Диагностика и вход во встречу:

```bat
jazz-scribe.cmd doctor
jazz-scribe.cmd live
```

Без живой комнаты: `jazz-scribe.cmd live --mock` или `jazz-scribe.cmd simulate --asr mock`.  
Полное руководство: [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md). Памятка на лайв (5 мин): [`docs/live-operator-runbook-ru.md`](docs/live-operator-runbook-ru.md).

> Текущий пакет: **v0.1.37** (каналы full zip и logic ~0.4 MB). Тег `v0.1.37` — только после зелёного dry-run с `main`.

## Возможности простым языком

- Раздельные дорожки участников (кто что сказал).
- Русский ASR на CPU: по умолчанию **GigaAM v2** (`v2_rnnt` / `v2_ctc` в профилях).
- Команды из чата встречи: `/scribe start|pause|resume|note|status|stop|leave` (выход — с `confirm`).
- Файлы встречи локально: `transcript.md`, `protocol.md`, заметки, логи — в `meetings\<id>\`.

---

## Для разработчиков

### Архитектура (кратко)

Видимый бот SaluteJazz (Web SDK bridge) → PCM по участникам → локальный ASR → артефакты встречи → протокол (rules / локальный или явно разрешённый облачный LLM).  
Подробнее: [`docs/architecture/README.md`](docs/architecture/README.md), ADR [`docs/adr/`](docs/adr/README.md).

### Установка из исходников

Требуется Python 3.11+ и Node.js 20+.

```bat
python -m pip install -e ".[dev]"
python -m pytest -q
cd bridge && npm ci && npm test
```

### ASR-профили

Дефолт продукта: **`asr=auto`**. Для `ru` — **GigaAM `v2_rnnt`**, если установлен `[asr-gigaam]` (входит в portable zip); иначе Whisper. Для non-RU — Whisper первым.

| Профиль | GigaAM (RU auto) | Whisper fallback | RAM (ориентир) |
|---------|------------------|------------------|----------------|
| `fast` | `v2_ctc` | `small` | ~1.5–2 ГБ |
| `balanced` | `v2_rnnt` (~449 МиБ download) | `medium` | ~2–3 ГБ |
| `quality` | `v2_rnnt` | `large-v3-turbo` (~5 ГБ) | до ~5 ГБ |

```bat
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd live
jazz-scribe.cmd selftest --mode live
jazz-scribe.cmd serve-ingest --asr auto --asr-profile fast
```

### Переменные окружения (секреты только локально)

| Переменная | Назначение |
|------------|------------|
| `JAZZ_SDK_KEY` / `_FILE` | Ключ SaluteJazz Studio |
| `JAZZ_ROOM_URL` или `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD` | Комната |
| `JAZZ_LLM_API_KEY` | Только при явном облачном LLM |
| `TYPESAFE_API_KEY` | Jev (релизный гейт / `--jev`) |
| `JAZZ_SCRIBE_OPERATORS` | Whitelist операторов `/scribe` |

Облако LLM — только opt-in (`allow_cloud`). Подробности: [`docs/config/README.md`](docs/config/README.md), [`docs/privacy.md`](docs/privacy.md).

### Что в portable zip

`jazz-scribe.cmd`, `runtime/python`, `runtime/node`, `bridge/`, `models/` (манифесты; **веса не в zip**), `meetings/`, `logs/`, `docs/runbook/`, CLI options.

### Результаты встречи

В `meetings/<meeting-id>/`: `participants.json`, `events.jsonl`, `transcript.jsonl` / `.md`, `protocol.json` / `.md`, `run_meta.json`. Очистка:

```bat
jazz-scribe.cmd meetings list
jazz-scribe.cmd meetings purge --older-than-days 30 --yes
```

### Обновление portable

[`scripts/update-jazz-scribe.cmd`](scripts/update-jazz-scribe.cmd) — без admin; каналы full/logic: [`docs/runbook/release-channels-ru.md`](docs/runbook/release-channels-ru.md).

### Тестирование

```bat
python -m pytest -q
python -m ruff check .
cd bridge && npm test
```

Jev — обязательный гейт приёмки релиза (`jev-acceptance.yml`); локально `--jev` opt-in.  
Регламент: [`docs/runbook/qa-agent-release-acceptance-ru.md`](docs/runbook/qa-agent-release-acceptance-ru.md).

### Документация

| Раздел | Содержание |
|--------|------------|
| [`docs/README.md`](docs/README.md) | Оглавление |
| [`docs/runbook/user-guide-ru.md`](docs/runbook/user-guide-ru.md) | Пользовательское руководство |
| [`docs/cli-options-ru.md`](docs/cli-options-ru.md) / [`en`](docs/cli-options-en.md) | Полные таблицы CLI |
| [`docs/runbook/troubleshooting-ru.md`](docs/runbook/troubleshooting-ru.md) | Типовые ошибки |
| [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md) | Portable Windows |
| [`docs/backlog.md`](docs/backlog.md) | Статусы задач |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Процесс разработки |

### Этика и ограничения

- Бот **не скрывается** (display name по умолчанию `Протоколист (запись)`).
- Организатор предупреждает участников; скрытая запись не поддерживается.
- Только официальный SaluteJazz Web SDK; UI scraping вне scope.
- Секреты — только `.env` / env / Cursor Secrets.

## Лицензия

MIT — см. [`LICENSE`](LICENSE).
