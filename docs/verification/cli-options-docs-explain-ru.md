# Отчёт: CLI options docs + `--explain` / `--lang`

Дата: 2026-12-08 (Europe/Moscow)  
Ветка: `cursor/cli-options-docs-explain`  
База: `origin/main` @ `0a39f25` (пакет **v0.1.29**)  
Задача: SAV-115 / описание всех опций RU+EN, ключ пояснения.

## Что сделано

1. **Design note:** `docs/design/cli-options-docs-explain-ru.md`.
2. **SSOT:** `docs/cli-options.yaml` (+ копия `src/jazz_scribe/cli_options.yaml` в package-data).
3. **Парсер без PyYAML:** `src/jazz_scribe/cli_options_yaml.py` (stdlib-подмножество).
4. **Каталог / explain / lang:** `src/jazz_scribe/cli_catalog.py`.
5. **Лёгкий вход:** `src/jazz_scribe/cli_entry.py` — при `--explain` не импортирует тяжёлый `cli.py`; console script / `__main__` переведены на него.
6. **CLI:** пре-парсинг `--lang`/`--explain` (как `--debug`); help-строки из yaml; `--lang` влияет на секции argparse (RU).
7. **Генератор:** `scripts/gen_cli_docs.py` → `docs/cli-options-ru.md`, `docs/cli-options-en.md` (`--check`).
8. **Тесты:** `tests/test_cli_options_docs.py` (11 проверок).
9. **Лаунчер:** `jazz-scribe.cmd` — `--explain`/`--lang` пропускаются в Python; строки в `:help`.
10. **Ссылки:** `docs/cli-reference-ru.md`, `README.md`, `docs/README.md`, `packaging/README.txt`.

Версию, CHANGELOG, `docs/release-notes/` **не** меняли. Поведение команд (defaults/коды) **не** меняли; логи и `errors_ru` **не** переводили.

## Подсчёт опций

| Источник | Число |
|----------|-------|
| `add_argument` в `cli.py` (AST) | **173** |
| записи опций в yaml (ASR один раз) | **173** |
| исторический baseline заказчика | 171 |
| дельта | **+2** (`--lang`, `--explain`) |

ASR: **14** флагов × **12** команд в `applies_to` (не 13: в коде 12 вызовов `_add_asr_args`).  
Развёрнутое покрытие `(command, flag)` = 159 уникальных слотов команд+root + 14×12 ASR = согласовано двусторонним дрейф-тестом.

## Приёмка (факты)

### 1) `jazz-scribe --explain` RU / EN

```text
$ python3 -m jazz_scribe --explain
# exit 0
jazz-scribe — локальный бот-участник SaluteJazz: раздельный ASR по спикерам на CPU,
артефакты в meetings/, протокол (локальный extractive или явно разрешённый облачный LLM).
…
```

```text
$ python3 -m jazz_scribe --lang en --explain
# exit 0
jazz-scribe is a local SaluteJazz participant bot: per-speaker CPU ASR,
…
```

Полные тексты сохранены при прогоне в `/tmp/accept/explain_ru.txt` (7 строк) и `explain_en.txt` (8 строк).

### 2) `live --explain --asr-profile`

```text
$ python3 -m jazz_scribe live --explain --asr-profile
# exit 0
## live: --asr-profile
Speed/quality profile (ADR-0002): …   # (lang default ru → русский explain)
```

Файл: `/tmp/accept/explain_asr_profile.txt` (5 строк). Exit **0**.

### 3) `--help` EN / RU без смеси описаний

- EN: кириллицы в `/tmp/accept/help_en.txt` — **нет** (`grep` пуст).
- RU: секции «позиционные аргументы» / «опции»; `-h` → «показать эту справку и выйти».
- Stdlib `usage:` остаётся на английском (ограничение argparse; заголовки секций и наши help переведены).

### 4) `python scripts/gen_cli_docs.py --check`

Exit **0**.

### 5) Числа yaml == argparse

**173 == 173** (см. таблицу выше; +2 к 171 из‑за `--lang`/`--explain`).

### 6) Сгенерированные md

| Файл | Строк | Байт |
|------|------:|-----:|
| `docs/cli-options-ru.md` | 540 | 28212 |
| `docs/cli-options-en.md` | 541 | 21658 |

Первые 10 строк — шапка «Generated… DO NOT EDIT» + заголовок (проверено `head -n 10`).

### 7) CI / PowerShell 5.1

- Локально: **ruff** `src tests` — clean; полный **pytest** — **1285 passed, 2 skipped**.
- GitHub CI feature head `e82a712`: [run 47985509459](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47985509459) — **success** (Europe/Moscow ~07:18–07:26).
  - Lint pass; Test py3.11/3.12/3.13 pass; PowerShell script tests (**pwsh** на Ubuntu) pass; Package (portable zip smoke) **skipped** на PR (как в текущем `main`).
- Tip после verification-дока: один раз flake `test_three_hour_extractive_perf_budget` на py3.11 (130.6 ms > 100 ms, не наш diff) → empty commit `918377d` → CI снова **success**.
- **Windows PowerShell 5.1** локально **недоступен**; джоба Windows PS 5.1 из [#197](https://github.com/ca11mebaraka/jazz-scribe/pull/197) на базе этого PR **ещё не в main** → в этих CI-прогонах её не было. pwsh Pester ≠ Windows PS 5.1.

### 8) `tests/test_cli_options_docs.py`

**11** тестов, все зелёные.

Негатив (временно добавлен `--definitely-not-a-real-flag` в yaml):

```text
FAILED test_every_yaml_option_in_argparse
AssertionError: yaml options absent from argparse: [' --definitely-not-a-real-flag']
NEG_EXIT 1
```

Откат yaml → тест снова зелёный (`AFTER_REVERT … exit 0`).

## Лаунчер

Выбор: **пропускать** `--explain`/`--lang` в Python (уже `%*`); добавить строки в `:help`.  
Проверено: разбор текста `jazz-scribe.cmd` + Python-тест `test_launcher_cmd_mentions_explain_and_passthrough`.  
**Реальный `cmd.exe` не проверялся** (среда Linux).

## Безопасность / ревью diff

- Секреты в explain/help не печатаются; для `live` / `--allow-cloud` / `--trust-system-ca` / `--base-url` / `--provider` / `--protocol-provider` есть явные privacy/network формулировки.
- Ошибки `--explain` идут через `errors_ru` (код 2), язык ошибок не переключается `--lang`.
- Тяжёлые зависимости на пути `--explain` через `cli_entry` не импортируются.

## Что осталось / блокеры

- Зелёный GitHub CI на PR (включая PS 5.1 после мержа #197) — **после push**.
- Реальный прогон `jazz-scribe.cmd` на Windows / cmd.exe — не выполнен здесь.
- Часть explain-текстов для редких симуляторов — шаблонные, но с defaults/choices; критичные privacy-флаги и команды оператора — курированы вручную.
- Не мержить (по заданию).
