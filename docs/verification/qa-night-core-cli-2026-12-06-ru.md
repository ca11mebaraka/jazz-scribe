# Ночной QA: Python-ядро и CLI (2026-12-06)

Репозиторий: `ca11mebaraka/jazz-scribe` @ `main` (база **v0.1.21**, версию/теги не трогали).  
Область: тестовое покрытие и регрессии Python-ядра + CLI. **Не трогали** `bridge/` и формулы метрик evals (SOVA/hillclimb — другая смена). Раунд 3: тесты evals-раннера, Pester для ps1, UX ошибок CLI, clean-room README.

## 1. Покрытие (coverage)

| Срез | Старт ночи | После раунда 1 | После раунда 2 |
|------|------------|----------------|----------------|
| TOTAL (omit evals_*/tts_cli) | ~73% | ~76% | **~84.5%** |
| `cli` | ~59% | ~70% | **94.1%** |
| `asr` (пакет) | — | — | **90.5%** |
| `protocol` (`llm/`) | — | — | **90.1%** |
| `postprocess` | ~82% | ~85% | **94.6%** |
| `config` (asr+llm) | — | — | **100%** |

### CI floors (не ломают зелёный CI)

- `tool.coverage.report.fail_under = 70` + `--cov-fail-under=70` в Test job  
- `scripts/check-critical-coverage.py`: cli/asr/protocol_llm/postprocess/config **≥ 85%**  
- omit: `selftest/evals_{analyze,hillclimb,loop}.py`, `tts_cli.py`

## 2. Mutation testing (mutmut)

Фокус: `polish.py`, `factory.py`, `asr/config.py`, `dotenv_util.py` (`scripts/run-mutmut-core.sh`).

| Прогон | Killed 🎉 | Survived 🙁 | Timeout |
|--------|-----------|-------------|---------|
| До killer-тестов | 332 | 309 | 9 |
| После `tests/test_mutmut_killers.py` | **362** | **286** | 9 |

Оставшиеся survivors в основном эквивалентны.

## 3. Follow-ups backlog (ядро/CLI, без решений заказчика)

| Follow-up | Статус |
|-----------|--------|
| MockAsrEngine `set_profile` vs `PROFILE_MODELS` | **Закрыто** |
| Silero VAD / gigaam mocks / CLI dispatch | **Закрыто** |
| Peak RSS / GigaChat Win / SDK bot / AudioWorklet | **Не трогали** (заказчик) |

## 4. Совместимость

- CI Test matrix: **Python 3.11 + 3.12** (Package job только 3.12).  
- Clean install: `scripts/verify_clean_install.py` (CI light).  
- README quickstart: `scripts/verify_readme_quickstart.py` (snippets в CI; полный clean venv локально).

## 5. Раунд 3 — evals runner / PowerShell / CLI UX

| Тема | Что сделано |
|------|-------------|
| Evals runner tests | history parse + corrupt lines; promote/rollback streak/cap; `config/evals.toml` thresholds; corrupt `state.json` → defaults; CLI `evals status`; hillclimb `yo_to_ye` artifacts |
| PowerShell | Pester: `tests/powershell/*` — version/semver, zip-slip, preserve models/meetings/logs, DryRun; package-windows layout/version. CI job **ubuntu + pwsh** (не удлиняет Package-build) |
| Zip-slip fix | `Expand-SafeArchive` нормализует `/` vs `\` (Linux CI) |
| CLI errors | RU + hint + `[code]` на stderr; `--debug` для traceback; коды 0/1/2 в `docs/cli-reference-ru.md` |
| Clean-room README | snippets gate в CI; полный empty-venv smoke в скрипте |

## 6. CLI-справочник

Раунд 3: добавлены `--debug` и таблица кодов выхода / формат ошибок.

## 7. Коммиты

Раунд 1: `555570c`…`fee9fbe`. Раунд 2: `47a5ad1`…`946eb07`. Раунд 3: см. git log на `main` после пуша.
