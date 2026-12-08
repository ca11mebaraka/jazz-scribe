# Дизайн: описание CLI-опций, `--explain`, `--lang`

Дата: 2026-12-08 (Europe/Moscow)  
Статус: **design → implement** (ветка `cursor/cli-options-docs-explain`)  
Репозиторий: `ca11mebaraka/jazz-scribe` (пакет **v0.1.29**, база `origin/main` @ `0a39f25`)  
Задача: SAV-115 / заказчик — описание всех опций RU+EN, ключ пояснения в скрипте.

## 1. Цель

1. Полное описание **всех** опций CLI на **русском и английском**.
2. Ключ **`--explain`**: пояснение инструмента / команды / конкретных опций словами (не копия `help`).
3. Ключ **`--lang ru|en|auto`**: язык справки и `--explain` (не логов и не `errors_ru`).
4. Единый источник истины → `--help`, `--explain`, генерируемые markdown-доки.
5. Поведение команд **не менять**; версию / CHANGELOG / `docs/release-notes/` не трогать.

## 2. Инвентаризация (перепроверено на базе)

| Метрика | Значение |
|---------|----------|
| `src/jazz_scribe/cli.py` | 1915 строк |
| вызовов `add_argument(` | **171** |
| `add_parser(` (подкоманды + вложенные) | **29** |
| вызовов `_add_asr_args` | **13** (14 флагов ASR × 13 ≈ 182 «развёрнутых» слотов; в yaml ASR — один блок) |
| `help=` литералы / с кириллицей | смешанная RU+EN справка (дефект) |

Подкоманды: `self-check`, `doctor`, `preflight`, `completion`, `fetch-models`, `simulate`, `replay`, `protocol`, `serve-ingest`, `load-sim`, `stress-sim`, `long-meeting-sim`, `contention-sim`, `resilience-load`, `chaos-soak`, `meetings` (`list`/`purge`), `selftest`, `evals` (`loop`/`status`/`fetch-corpus`/`hillclimb`), `selftest-dual-join`, `glossary` (`suggest`/`explain`), `live`.

**Замечание по базе:** PR [#197](https://github.com/ca11mebaraka/jazz-scribe/pull/197) (джоба Windows PowerShell **5.1**) на момент старта работы **открыт**, в `main` ещё не влит. Ветка строится от актуального `main` как указано; приёмка «CI включает PS 5.1» зависит от мержа #197 или появления джобы иначе.

## 3. Варианты и выбор

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. 171×2 текста прямо в `add_argument(help=…)` | Дублирование в коде | Просто старт | Смесь языков остаётся; доки дрейфуют; нет explain |
| B. Отдельные RU/EN md вручную | Только доки | Быстро для чтения | Нет `--explain`; дрейф с argparse |
| **C. SSOT yaml + loader + генератор (рекомендация)** | `docs/cli-options.yaml` → help / explain / md | Один источник, три потребителя; дрейф-тесты | Объём контента; нужен парсер yaml без тяжёлой runtime-зависимости |

**Выбор: C.**

## 4. Единый источник: `docs/cli-options.yaml`

### 4.1. Схема записи

Глобально:

```yaml
tool:
  ru: "…"
  en: "…"
  explain_ru: "…"
  explain_en: "…"

meta:
  lang_default: ru

# Общий блок ASR (один раз)
asr_common:
  applies_to: [preflight, simulate, replay, serve-ingest, load-sim, stress-sim,
               long-meeting-sim, contention-sim, resilience-load, selftest,
               "evals loop", live]
  options:
    - flag: --asr
      takes_value: true
      choices: [mock, gigaam, …]
      default: mock   # live переопределяет на auto — отметить в explain
      ru: "…"
      en: "…"
      explain_ru: "…"
      explain_en: "…"

commands:
  - command: live          # или "meetings list"
    ru: "…"
    en: "…"
    explain_ru: "…"
    explain_en: "…"
    options:
      - flag: --trust-system-ca
        takes_value: false
        default: false
        ru: "…"
        en: "…"
        explain_ru: "…"   # явно: куда уходит TLS/трафик
        explain_en: "…"
```

Поля опции: `command` (или наследование от родителя), `flag`, `takes_value`, `choices`, `default`, `ru`, `en`, `explain_ru`, `explain_en`.  
Позиционные аргументы (`fixture`, `shell`, `meeting`, …) тоже записываются (`flag` = имя/metavar, `positional: true`).

### 4.2. Подсчёт «yaml == argparse»

- **Сырой** счётчик argparse: число вызовов `add_argument` = **171** (включая позиционные и `--debug`/`--version` на корне).
- **В yaml:** ASR-опции хранятся **один раз** с `applies_to`; плюс уникальные опции команд; плюс записи команд; плюс `tool`.
- Тест дрейфа сравнивает **развёрнутое** множество `(command, flag)`:
  - каждая опция argparse покрыта yaml (прямо или через `asr_common`);
  - каждая yaml-опция существует в argparse;
  - `|yaml_expanded| == |argparse_options|` — оба числа печатаются в отчёте.
- Если сырой yaml-file count ≠ 171 — это ожидаемо из‑за дедупа ASR; объяснение обязательно в verification-отчёте.

### 4.3. Runtime-копия без PyYAML

- Runtime-зависимостей yaml в пакете **нет** (portable и так минимален: только `tzdata` на Windows).
- Парсер: stdlib-подмножество YAML (словари, списки, скаляры, `|`/`>` блоки, комментарии) в `jazz_scribe/cli_options_yaml.py`.
- SSOT в репо: `docs/cli-options.yaml`.
- Копия для install/zip: `src/jazz_scribe/cli_options.yaml` (package-data); тест требует **байт-в-байт** совпадения с `docs/`.
- `scripts/gen_cli_docs.py` при записи синхронизирует копию в `src/jazz_scribe/`.
- `package-windows.ps1`: package-data уже кладёт файл в site-packages при `pip install`; дополнительно проверяем тест состава / манифеста при необходимости.

## 5. `--lang` и `--explain`

### 5.1. Пре-парсинг (как `_extract_debug_flag`)

```text
_extract_lang_flag  → (argv', lang)   # ru|en|auto; default ru
_extract_explain_flag → (argv', explain: bool)
```

Разрешение `auto`: `JAZZ_LANG` → иначе `LANG`/`LC_ALL` (префикс `ru`/`en`) → иначе `ru`.

Влияет на: `--help` (строки help/description/epilog из yaml), `--explain`, генерируемые тексты справки.  
**Не** влияет на: логи, `errors_ru`, баннеры ошибок.

### 5.2. Семантика `--explain`

| Вызов | Результат |
|-------|-----------|
| `jazz-scribe --explain` | `tool.explain_*` |
| `jazz-scribe live --explain` | шаги команды `live` |
| `jazz-scribe live --explain --asr-profile [--vad …]` | пояснение перечисленных опций |

Текст: что произойдёт; файлы / сеть / секреты; choices; default и зачем; зависимости от других опций.  
Для денег/приватности/сети (`live`, `--trust-system-ca`, `--allow-cloud`, `--base-url`, `--provider`, `--protocol-provider`): явно — уходит ли аудио/текст наружу и куда.

Код выхода: **0** при успехе; неизвестная опция → **2** через `errors_ru` (`cli_usage` / новый код `cli_explain_unknown`).  
Без сети / моделей / секретов: путь explain не вызывает fetch/live/ASR.

**Лёгкий вход:** console script и `python -m jazz_scribe` идут через тонкий `cli_entry.py`: при `--explain` загружаются только catalog/yaml/`errors_ru`, **без** импорта тяжёлого `cli.py` (asr/llm/live/…). Обычные команды по-прежнему делегируют в `cli.main`.

### 5.3. `--help` на одном языке

При сборке argparse help-строки и `description` подставляются из yaml для выбранного `lang`. Цель: весь `--help` на RU **или** EN, без смеси. Корневые `--debug`/`--version`/`--lang`/`--explain` тоже из yaml.

## 6. Генератор и тесты

1. `scripts/gen_cli_docs.py` → `docs/cli-options-ru.md`, `docs/cli-options-en.md`.  
   Шапка: «сгенерировано, не редактировать; правь `docs/cli-options.yaml`».  
   `--check` → exit 0/1 без записи.
2. `tests/test_cli_options_docs.py`: двусторонний дрейф argparse↔yaml; непустые `ru`/`en`/`explain_*`; md == генератор `--check`; sync docs↔src copy; негатив (выдуманная опция → fail).
3. Не ломать `tests/test_docs_cli_drift.py` (упоминания флагов в существующих доках).
4. Ссылки на оба md в `docs/cli-reference-ru.md`, `README.md`, `docs/README.md`.
5. `packaging/README.txt`: упомянуть `--explain` и `--lang`.

## 7. Лаунчер `jazz-scribe.cmd`

Сейчас перехватывает только `--self-check`, `--fetch-models`, `--help` / пустой argv.  
**`--explain` / `--lang` уже попадают в Python** (`%*` ветка) — **специальный перехват не нужен**.

Выбор:

- **Пропускать** `--explain`/`--lang` в Python (status quo для этих ключей).
- **Добавить** строки в `:help` лаунчера (как пользоваться `--explain` / `--lang`).
- Не менять перехват bare `--help` (короткая portable-справка); полный билингвальный help — через Python (`jazz-scribe.cmd live -h`, `jazz-scribe.cmd --lang en -h` уже идёт в Python, т.к. первый аргумент не `--help`).

Проверка: Python-тест разбора `.cmd` (наличие `:help` строк / отсутствие early-exit для `--explain`). **Реальный `cmd.exe` в этой среде недоступен** — честно фиксируется в отчёте. Windows PowerShell 5.1 — через CI-джобу (после #197).

## 8. Границы

- Не мержить; не менять версию, CHANGELOG, `docs/release-notes/`.
- Не менять семантику команд / defaults / коды выхода команд.
- Не переводить логи и сообщения об ошибках.
- Контент explain пишется по реальному коду `cli.py` и обработчиков, без выдумок.

## 9. План внедрения (роли)

1. **Архитектор** — этот design note (до кода).  
2. **Разработчик** — yaml schema, loader, `cli_entry`, пре-парсинг, подстановка help, gen script, лаунчер help.  
3. **QA** — `test_cli_options_docs.py`, приёмка explain/help/gen `--check`, негатив yaml.  
4. **Безопасность/ревью** — diff до PR: нет утечки секретов в текстах; privacy-формулировки для cloud/TLS.  
5. **Оператор** — ссылки в cli-reference/README/packaging; verification-отчёт `docs/verification/cli-options-docs-explain-ru.md`.
