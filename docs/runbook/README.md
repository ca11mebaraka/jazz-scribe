# Runbook

Операционные инструкции для jazz-scribe (актуально для **v0.1.21**). Live join / PCM / ASR проверены; см. [`../verification/`](../verification/).

## Документы раздела

| Файл | Тема |
|------|------|
| [`user-guide-ru.md`](user-guide-ru.md) | Установка, профили, live, selftest, `/scribe` |
| [`portable-windows.md`](portable-windows.md) | Раскладка portable, reconnect |
| [`release-windows-ru.md`](release-windows-ru.md) | Репетиция / тег / SHA256 / checklist |
| [`update-windows-ru.md`](update-windows-ru.md) | `scripts/update-jazz-scribe.cmd` |
| [`asr-and-bridge.md`](asr-and-bridge.md) | ASR engines + bridge |
| [`llm-local.md`](llm-local.md) | Локальный LLM |
| [`live-join-verification.md`](live-join-verification.md) | Чек-лист live join |
| [`troubleshooting-ru.md`](troubleshooting-ru.md) | ENOENT, turbo RAM, cp1252, … |
| [`../cli-reference-ru.md`](../cli-reference-ru.md) | CLI ↔ `--help` |

Архитектура: [`../architecture/README.md`](../architecture/README.md). ADR: [`../adr/README.md`](../adr/README.md).

## Install without administrator rights

1. Распакуйте `jazz-scribe-0.1.21-win-x64.zip` в каталог пользователя (не `Program Files`).
2. Не требуются службы, драйверы, правки HKLM или системного PATH.
3. Модели ASR скачиваются в локальный `models/` (`jazz-scribe.cmd fetch-models` / первый RU `auto`).
4. Секреты — только в окружении / `.env` / файле вне git.
5. Дымовая проверка: `jazz-scribe.cmd self-check` (ожидайте `asr-whisper` и `asr-gigaam`).

Обновление: [`update-windows-ru.md`](update-windows-ru.md). ADR-0004.

Чат комнаты и IPC control: [`../architecture/ipc.md`](../architecture/ipc.md), дизайн [`../design/chat-and-control-ru.md`](../design/chat-and-control-ru.md). Bridge browser bundle — **ESM** (нужно для `chatPlugin`).

## Secrets: SaluteJazz SDK key

| Способ | Как |
|--------|-----|
| **Основной** | Переменная окружения `JAZZ_SDK_KEY` |
| **Опционально** | Файл вне репозитория; путь через `JAZZ_SDK_KEY_FILE` |
| **Cursor Cloud** | Секрет `JAZZ_SDK_KEY` в Secrets; **не** в чат |

Правила: значение не коммитить, не логировать, не писать в issues/PR/отчёты. В диагностике — только факт наличия и длина. Пример: `.env.example`.

### Ротация при утечке

1. В SaluteJazz Studio отозвать / перевыпустить ключ.
2. Обновить `JAZZ_SDK_KEY` в `.env`, Cursor Secrets, runners.
3. Удалить старые копии файлов ключа.
4. Проверить history на случайную вставку.
5. Детали инцидента не публиковать в репозитории.

## Run

```bat
jazz-scribe.cmd self-check
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd live
jazz-scribe.cmd selftest --mode offline --perfect-hyp --corpus smoke_ru
```

Из исходников:

```bat
python -m pip install -e ".[dev]"
python -m jazz_scribe --help
```

Живой join: Python ingest + Node bridge ([`asr-and-bridge.md`](asr-and-bridge.md)).

## Diagnostics (кратко)

| Симптом | Куда |
|---------|------|
| Не стартует / missing runtime | `self-check`; полный список — [`troubleshooting-ru.md`](troubleshooting-ru.md) |
| `JAZZ_SDK_KEY` missing | Env / `.env` / Secrets |
| Пустой транскрипт | PCM / pause / bridge log |
| Медленный ASR / OOM | профиль; `--asr-low-memory`; RU `auto`→GigaAM |
| Ошибка LLM | endpoint/ключ; `provider=none` |
| ENOENT dual-join / cp1252 / turbo | [`troubleshooting-ru.md`](troubleshooting-ru.md) |

Логи: `logs/`. **Не** вставляйте пароли и ключи в issue.
