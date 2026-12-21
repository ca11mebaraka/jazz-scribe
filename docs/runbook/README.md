# Runbook

Операционные инструкции для jazz-scribe (актуально для **v0.1.37**). Live join / PCM / ASR проверены; см. [`../verification/`](https://github.com/ca11mebaraka/jazz-scribe/tree/v0.1.37/docs/verification).

## Документы раздела

| Файл | Тема |
|------|------|
| [`user-guide-ru.md`](user-guide-ru.md) | Установка, doctor/preflight, профили, live, selftest, `/scribe` |
| [`../live-operator-runbook-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/live-operator-runbook-ru.md) | Лайв за 5 мин: чеклист, сбои, пакет диагностики |
| [`portable-windows.md`](portable-windows.md) | Раскладка portable, reconnect |
| [`macos-acceptance-ru.md`](macos-acceptance-ru.md) | Приёмка macOS zip+shell на MacBook Air M3 |
| [`README-macos.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/README-macos.md) | Распаковка macOS, quarantine, `JAZZ_SCRIBE_HOME`, обновление zip |
| [`release-windows-ru.md`](release-windows-ru.md) | Репетиция / тег / SHA256 / checklist / **Jev acceptance** (без Authenticode) |
| [`qa-agent-release-acceptance-ru.md`](qa-agent-release-acceptance-ru.md) | Регламент QA: обязательный Jev + закрытие issues |
| [`templates/release-acceptance-report-ru.md`](templates/release-acceptance-report-ru.md) | Шаблон отчёта приёмки (таблица Jev golden) |
| [`release-channels-ru.md`](release-channels-ru.md) | Каналы full + logic: выпуск, updater `-Mode`, откат |
| [`update-windows-ru.md`](update-windows-ru.md) | `scripts/update-jazz-scribe.cmd` |
| [`update-from-0.1.27-bom-ru.md`](update-from-0.1.27-bom-ru.md) | Обход: 0.1.22–0.1.29 updater без BOM → full-zip 0.1.31 поверх |
| [`asr-and-bridge.md`](asr-and-bridge.md) | ASR engines + bridge |
| [`llm-local.md`](llm-local.md) | Локальный LLM / hybrid / ADR 0012 |
| [`chaos-soak-ru.md`](chaos-soak-ru.md) | `chaos-soak` + live resilience mock-сценарии |
| [`weak-machine-ru.md`](weak-machine-ru.md) | Слабый CPU: ядра/RAM/диск, потоки GigaAM, RTF≈1 |
| [`live-join-verification.md`](live-join-verification.md) | Чек-лист live join |
| [`troubleshooting-ru.md`](troubleshooting-ru.md) | preflight, 48 кГц, ASR-очередь, Windows RSS, … |
| [`../cli-reference-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/cli-reference-ru.md) | CLI ↔ `--help` (doctor / preflight / chaos-soak / glossary) |
| [`../morning-checklist-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/morning-checklist-ru.md) | Утро после ночной смены |
| [`../release-notes/v0.1.23-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/release-notes/v0.1.23-ru.md) | Заметки кандидата 0.1.23 |

Архитектура: [`../architecture/README.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/architecture/README.md). ADR: [`../adr/README.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/adr/README.md) (0011 direct-push; 0012 protocol hybrid).
## Install without administrator rights

1. Распакуйте `jazz-scribe-0.1.37-win-x64.zip` в каталог пользователя (не `Program Files`).
2. Не требуются службы, драйверы, правки HKLM или системного PATH.
3. Модели ASR скачиваются в локальный `models/` (`jazz-scribe.cmd fetch-models` / первый RU `auto`).
4. Секреты — только в окружении / `.env` / файле вне git.
5. Дымовая проверка: `jazz-scribe.cmd self-check` (ожидайте `asr-whisper` и `asr-gigaam`).

Обновление: [`update-windows-ru.md`](update-windows-ru.md). ADR-0004.

Чат комнаты и IPC control: [`../architecture/ipc.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/architecture/ipc.md), дизайн [`../design/chat-and-control-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/design/chat-and-control-ru.md). Bridge browser bundle — **ESM** (нужно для `chatPlugin`).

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
| Не стартует / missing runtime | `doctor` / `self-check`; полный список — [`troubleshooting-ru.md`](troubleshooting-ru.md) |
| Перед live | `preflight --url …` |
| `JAZZ_SDK_KEY` missing | Env / `.env` / Secrets |
| Пустой транскрипт / WER cliff | PCM / 48 кГц / pause / bridge log |
| Медленный ASR / OOM / очередь | профиль; `--asr-low-memory`; deferred; RU `auto`→GigaAM |
| Chaos / resilience | [`chaos-soak-ru.md`](chaos-soak-ru.md); `resilience-load` |
| Ошибка LLM | endpoint/ключ; `provider=none` / `hybrid` — [`llm-local.md`](llm-local.md) |
| ENOENT dual-join / cp1252 / turbo / Win RSS | [`troubleshooting-ru.md`](troubleshooting-ru.md) |
| Релиз / dry-run | [`release-windows-ru.md`](release-windows-ru.md); каналы full/logic — [`release-channels-ru.md`](release-channels-ru.md) |

Логи: `logs/`. **Не** вставляйте пароли и ключи в issue.

## Live resilience (кратко)

| Команда | Когда |
|---------|--------|
| `preflight` | Перед реальной комнатой |
| `resilience-load` | Нагрузка 30+ спикеров / reconnect flap (без SaluteJazz) |
| `chaos-soak --seed N` | Воспроизводимая матрица сбоев (mock) |
| `long-meeting-sim` | 2–3 ч ускоренно (RAM/lag/артефакты) |

Подробности и инварианты: [`chaos-soak-ru.md`](chaos-soak-ru.md). Релиз: [`release-windows-ru.md`](release-windows-ru.md).
