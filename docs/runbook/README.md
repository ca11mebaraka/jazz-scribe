# Runbook

Операционные инструкции для jazz-scribe. Детали join/ASR уточняются после live-проверки на тестовой комнате.

## Install without administrator rights

1. Распакуйте портативный дистрибутив в каталог пользователя (не `Program Files`).
2. Не требуются службы, драйверы, правки HKLM или системного PATH.
3. Модели ASR/LLM скачиваются в локальный `models/` (`jazz-scribe.cmd --fetch-models`).
4. Секреты — только в окружении / `.env` / файле вне git (см. ниже).
5. Дымовая проверка: `jazz-scribe.cmd --self-check`.

Полная раскладка, профили скорости и reconnect: [`portable-windows.md`](portable-windows.md). ADR-0004.
Обновление portable zip с Releases: [`update-windows-ru.md`](update-windows-ru.md) (`scripts/update-jazz-scribe.cmd`).
Пользовательское руководство: [`user-guide-ru.md`](user-guide-ru.md) (включая команды `/scribe` из чата).

Чат комнаты и IPC control: [`../architecture/ipc.md`](../architecture/ipc.md), дизайн [`../design/chat-and-control-ru.md`](../design/chat-and-control-ru.md). Bridge browser bundle — **ESM** (нужно для `chatPlugin`).

## Secrets: SaluteJazz SDK key

| Способ | Как |
|--------|-----|
| **Основной** | Переменная окружения `JAZZ_SDK_KEY` |
| **Опционально** | Файл вне репозитория (например `%LOCALAPPDATA%\jazz-scribe\secrets\jazz_sdk_key`), путь через `JAZZ_SDK_KEY_FILE` или config; имена покрыты `.gitignore` |
| **Cursor Cloud** | Заказчик добавляет секрет `JAZZ_SDK_KEY` в Secrets сам; **не** присылает значение в чат |

Правила:

- Значение ключа не коммитить, не логировать, не писать в issues/PR/отчёты/транскрипты.
- В диагностике окружения агентам допустим только факт наличия и длина; значение не печатать.
- Пример без значений: `.env.example`.

### Ротация при утечке

1. В SaluteJazz Studio отозвать / перевыпустить ключ проекта.
2. Обновить `JAZZ_SDK_KEY` в локальном `.env`, секретах Cursor и любых runners.
3. Удалить старые копии файлов ключа с диска.
4. Проверить git history / issues / чаты на случайную вставку (если попало — считать скомпрометированным).
5. Детали инцидента не публиковать в репозитории.

## Run

```bat
REM Secrets via environment or local .env — never commit real values
jazz-scribe.cmd --self-check
jazz-scribe.cmd simulate --asr mock --asr-profile balanced
jazz-scribe.cmd serve-ingest --asr mock --port 8765
```

Из исходников (разработчики):

```bat
python -m pip install -e ".[dev]"
python -m jazz_scribe --help
```

Живой join: Python ingest + Node bridge ([`asr-and-bridge.md`](asr-and-bridge.md)); комната — через Secrets (#4).

## Diagnostics

| Симптом | Что проверить |
|---------|----------------|
| Не стартует | `jazz-scribe.cmd --self-check`; `runtime/python` и `runtime/node` |
| `JAZZ_SDK_KEY` missing | Env / `.env` / Cursor secret; не просить ключ в чат |
| Нет входа в комнату | Ссылка/пароль локально; сеть; тариф SDK; лобби |
| Пустой транскрипт | Мост PCM; логи ingest без секретов |
| Медленный ASR | Профиль модели; RTF |
| Ошибка LLM | Endpoint/ключ в env; режим `llm=none` |

Логи: `logs/` рядом с приложением. **Не** вставляйте пароли и ключи в issue.

## Live join (#4)

Секреты комнаты — только через Cursor Secrets на **новом** агенте/VM. Пошаговая проверка: [`live-join-verification.md`](live-join-verification.md).

## Pending

- Тестовая комната SaluteJazz + пароль (Secrets у заказчика, не в чат).
- Live-прототип join: запускать **отдельным новым агентом** после Secrets (секреты, добавленные после старта VM, в старое окружение не попадают).
