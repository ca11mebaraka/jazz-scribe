# Дизайн: интерактивный URL конференции при live (#11 / SAV-116)

Дата: 2026-12-08 (Europe/Moscow)  
Статус: **design → implement**  
Репозиторий: `ca11mebaraka/jazz-scribe` (пакет **v0.1.30**, база `origin/main` @ `e22439c`)  
Ветка: `cursor/live-room-url-ask-fd8b`  
Заказчик: при запуске спрашивать URL конференции; переопределяет конфиг только на этот процесс.

## 1. Цель

1. В `live` и `selftest --mode live` уметь задать invite URL на **этот запуск**.
2. CLI `--room-url` перекрывает env; интерактивный ввод — поверх конфига, если приглашение разрешено.
3. `psw=` нигде не печатать целиком; `.env` не трогать; артефакты встречи без секрета.
4. Неинтерактивные/CI-пути без блокировки и без `EOFError`.

## 2. Как устроено сейчас (проверено по коду)

| Слой | Факт |
|------|------|
| Источник | `JAZZ_ROOM_URL` из процесса / `.env` (TOML-секции комнаты нет) |
| Разбор | `bridge/src/psw_codec.mjs` `parseRoomUrl` → roomId, password, serverUrl |
| Bridge | `resolveLiveRoomConfig` в `sdk_session.mjs`; явные `JAZZ_ROOM_ID` / `JAZZ_ROOM_PASSWORD` / `JAZZ_SERVER_URL` перекрывают поля из URL |
| Python | `session_id.room_slug_from_env`, `live.check_live_secrets` / `run_live`, `preflight`, `doctor` |
| CLI live | 9 флагов; URL-аргумента нет; `input()` в проекте нет |

## 3. Варианты

| | Суть | Плюсы | Минусы |
|---|------|-------|--------|
| A | Только `--room-url` | Просто | Нет UX «спросить при старте» |
| B | Ask в каждом потребителе env | Локально | Рассогласование slug/bridge |
| **C** | Один resolve → `os.environ["JAZZ_ROOM_URL"]` до первого чтения | Единый источник; bridge наследует env | Нужна дисциплина точки вызова |

**Выбор: C.**

## 4. Поведение

### 4.1. Где спрашивать

Только:

- `jazz-scribe live …`
- `jazz-scribe selftest --mode live …`

Остальные команды (`doctor`, `self-check`, `preflight`, `protocol`, `meetings`, evals, glossary, replay, simulate, serve-ingest, `*-sim`, chaos-soak, completion, load-sim, `selftest` offline, `selftest-dual-join`) — **без** приглашения и без чтения stdin для URL.

### 4.2. Приоритет разрешения

1. `--room-url URL` → значение запуска; приглашения нет.
2. Иначе, если ask разрешён → prompt; непустой ввод → значение запуска; Enter → оставить текущий env/конфиг.
3. Иначе → текущий `JAZZ_ROOM_URL` из env (после `load_dotenv`).

Разрешённое значение (если непустое) пишется в `os.environ["JAZZ_ROOM_URL"]` **до** `allocate_session_id` / preflight / spawn bridge / dual-join. Диск / `.env` не меняются.

### 4.3. Когда приглашения нет

Любое из:

- `not sys.stdin.isatty()`
- `--mock` (только live)
- `--no-ask-url`
- задан `--room-url`

Поведение как раньше. `input()` не вызывается → нет зависания на `< /dev/null` и нет `EOFError` из-за EOF на pipe. На TTY `EOFError`/`KeyboardInterrupt` от `input()` обрабатываются как «оставить конфиг» (без падения).

### 4.4. Текст UX

- Приглашение: `URL конференции [<masked>]:` или `URL конференции: ` если конфиг пуст.
- Маска: `?psw=` / `&psw=` → `***` (переиспользуемая функция).
- Enter: сообщение вроде `Используется адрес конференции из конфига.` и продолжение.
- После явного ввода: короткое подтверждение с **маской**.
- Пустой конфиг + Enter: те же ошибки/`exit 2`, что сейчас (`JAZZ_ROOM_ID|JAZZ_ROOM_URL` и т.д.) — не изобретать новые.

### 4.5. Секреты и артефакты

- Сырой URL не в stdout/stderr help/explain (в yaml-примерах — маска).
- `scrub_argv`: прятать значение после `--room-url` / `--room-url=…`.
- Не писать URL в `run_meta.json`, `events.jsonl`, `transcript*`, history.
- Передача в env дочернего bridge **допустима**; в артефакты встречи — нет.
- Никогда не создавать/перезаписывать `.env`.

## 5. API (модуль)

Новый `src/jazz_scribe/room_url.py`:

- `mask_room_url(url: str) -> str`
- `should_ask_room_url(*, mock: bool, no_ask_url: bool, room_url_cli: str | None, stdin_isatty: bool | None = None) -> bool`
- `apply_room_url(url: str | None) -> str | None` — setenv если непусто
- `resolve_and_apply_room_url(*, cli_url, mock, no_ask, input_fn=None, print_fn=None) -> str | None` — единая точка

Точки вызова:

- `live.run_live`: сразу после `_load_live_env`, до preflight / `check_live_secrets` / `_prepare_live_session`.
- `selftest.live.run_live_selftest` **или** `_cmd_selftest` при `mode==live`: сразу после `load_dotenv`, до dual-join / чтения комнаты.

CLI: флаги `--room-url` и `--no-ask-url` на `live` и `selftest` (для selftest ask только если `--mode live`).

## 6. Документация / лаунчер

- `docs/cli-options.yaml` (+ sync package yaml через `gen_cli_docs.py`): полные ru/en/explain_*; в explain `--room-url` явно: токен доступа, перекрывает `.env`, нигде не сохраняется.
- Перегенерация `docs/cli-options-ru.md` / `-en.md`.
- Краткие абзацы: `user-guide-ru.md`, `live-operator-runbook-ru.md`, `cli-reference-ru.md`.
- `.env.example`: только комментарий про ask / `--room-url` / `--no-ask-url`.
- `jazz-scribe.cmd`: `:help` перехватывает только первый аргумент `--help`/пусто; `live --room-url …` уходит в `%*` без искажений (проверка логикой; **cmd.exe в этой среде нет**).

## 7. Тесты (обязательны)

Юнит/CLI с явным stdin + monkeypatch `isatty`/`input` (не висеть):

1. `--room-url` перекрывает env; slug/consumers видят новое.
2. Enter → конфиг + сообщение.
3. Ввод значения применяется.
4. Маска в prompt / confirm / `--explain` / `--help`.
5. non-TTY: нет prompt, нет EOFError.
6. `--mock` / `--no-ask-url` / `--room-url`: нет prompt.
7. doctor / self-check / protocol / meetings list не читают stdin для URL.
8. sha256 `.env` до/после неизменен.
9. grep артефактов после `--room-url …?psw=SECRET` не находит `SECRET`.

## 8. Ограничения (не трогать)

- Версия, `CHANGELOG.md`, `docs/release-notes/`, `release.yml`
- `[project.scripts]` / entry point / fingerprint rules
- Merge PR запрещён заданием (вопреки общей preference merge-on-green)

## 9. Приёмка (оператор)

Показать фактический вывод: TTY-имитация prompt; Enter; ввод URL; `--room-url` без SECRET в выводе/артефактах; `live < /dev/null`; doctor/self-check/protocol без prompt; sha256 `.env`; `gen_cli_docs.py --check`; pytest зелёный; дождаться CI PR (в т.ч. Windows PS 5.1 / Package smoke). Известный флак `test_three_hour_extractive_perf_budget` — ретрай пустым коммитом с пометкой.
