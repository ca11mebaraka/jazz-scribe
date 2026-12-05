# Ночной QA: Python-ядро и CLI (2026-12-06)

Репозиторий: `ca11mebaraka/jazz-scribe` @ `main` (база **v0.1.21**, версию/теги не трогали).  
Область: тестовое покрытие и регрессии Python-ядра + CLI. **Не трогали** `bridge/` и evals-логику (другие смены).

Локально перед пушами: **pytest green** (итог **509** тестов на финальном HEAD смены), **ruff check src tests** green, **bridge `npm test`** 28 pass / 1 skip.

## 1. Покрытие (coverage)

| Срез | Старт смены | После |
|------|-------------|-------|
| TOTAL (без evals_* modules в прогоне) | ~73% | **~76%** |
| `cli.py` | ~59% | **~70%** |
| `asr/factory.py` | 92% (дыры auto EN / unknown) | **100%** (в skip-covered) |
| `asr/polish.py` | ~82% | **~89%** |
| `meeting_store` / `dotenv_util` | дыры read/BOM | **полный** |
| `roster` / `retention` | средне | **~98%** |

Критичные модули добраны тестами: ASR `auto`, polish чисел/глоссария, протокол/schema, каталоги встреч, конфиг/профили, CLI `--help`/dispatch.

## 2. Что добавлено (тесты)

- ASR factory: auto RU/EN порядок, unknown engine, gated `set_profile`, ImportError helpers  
- Polish: hypothesis на `normalize_ru_numbers`, загрузка JSON/TOML glossary, fuzzy opt-in path  
- Postprocess: пустой/odd PCM, тишина, галлюцинации, turbo, длинные реплики  
- CLI: `--help` всех подкоманд, version, simulate/protocol/load-sim/replay с unicode путями  
- MeetingStore / session_id: unicode имена, Windows-forbidden chars  
- dotenv fuzz + BOM; LLM config validation; protocol schema edges (hypothesis)  
- Segmenter: empty PCM, ~1h окон; audio_io corrupt/empty WAV; transport framing fuzz  
- Retention OSError; roster edges  
- CLI `selftest --mode offline --perfect-hyp`, `self-check`, meetings purge `--dry-run`  
- fs_security chmod OSError / Win noop; secrets file missing/empty  

Hypothesis добавлен в `dev` extras и `requirements/ci.txt`.

## 3. Баги, исправленные с тестами

| Баг | Фикс |
|-----|------|
| `engine=auto` → `resolve_model` падал в `small` (нет профиля) → VAD/turbo thresholds неверные | `resolve_model(auto)` по языку + VAD после выбора движка |
| UTF-8 BOM в `.env` отравлял первый ключ (`\ufeffKEY`) | `utf-8-sig` + strip BOM |
| `--meeting-id` с `<>:\"/\\|?*` ломал бы Win32 пути | `sanitize_meeting_folder_name` в store + `resolve_meeting_id` |
| Roster `assert` на `participant_id=None` ронял ingest | early-return |

## 4. CLI-справочник

Сверка `--help` всех команд с `docs/cli-reference-ru.md`. Дописаны: `--asr-glossary-fuzzy`, `--dry-run`, `load-sim` speakers/rounds/chunk, `fetch-models` profile **smoke**, evals extras (`--write-repo-artifacts`, `--no-update-state`, `--min-improvement`), `serve-ingest`.

## 5. Backlog (не закрывали issues)

Остаётся вне этой смены / низкий приоритет — см. также `docs/backlog.md`:

- `cli.py` ещё ~30% (live/serve-ingest/evals dispatch — частично чужая зона / нужны моки сети)  
- `vad.SileroVad` / `gigaam_engine` без установленных extras  
- Mock profile→model (`balanced`→turbo) расходится с `PROFILE_MODELS` (тестовый mock)  
- Peak RSS в live `run_meta` (#52) — не трогали  

## 6. Коммиты смены (ядро/CLI)

`555570c` … `3e7369c` — серия `test(asr|cli|core)` / `fix(asr|dotenv|meetings|roster)` / `chore(dev): hypothesis` + sync CLI doc. Пуш прямо в `main` после локальных green pytest/ruff/bridge; PR не создавались.
