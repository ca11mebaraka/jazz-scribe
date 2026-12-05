# Ночной QA: Python-ядро и CLI (2026-12-06)

Репозиторий: `ca11mebaraka/jazz-scribe` @ `main` (база **v0.1.21**, версию/теги не трогали).  
Область: тестовое покрытие и регрессии Python-ядра + CLI. **Не трогали** `bridge/` и evals-логику (другие смены).

Локально перед пушами раунда 2: **558 pytest**, **ruff**, **bridge npm** (28 pass / 1 skip), coverage gate green.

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

Оставшиеся survivors в основном эквивалентны (`find(…, None)`≈`0`, `or "XXXX"` при непустом text, косметика строк) или на слабо используемых ветках load_term_glossary. Killer-тесты закрыли: disk_mb unknown→0, preferred engine None/ru-/ru_, token `_` boundary, disabled+empty polish, repeated number phrases, dotenv quotes.

## 3. Follow-ups backlog (ядро/CLI, без решений заказчика)

| Follow-up | Статус |
|-----------|--------|
| MockAsrEngine `set_profile` vs `PROFILE_MODELS` | **Закрыто** — balanced→medium, quality→turbo |
| Silero VAD без torch | **Закрыто** — fallback EnergyVad + build_vad min_speech |
| gigaam без extras в CI | **Закрыто** — mocked chunk/longform + ImportError |
| cli live/serve-ingest/evals dispatch | **Закрыто** — mocked CLI wiring |
| Peak RSS live (#52) / GigaChat Win (#53) / SDK bot (#54) / AudioWorklet (#56) | **Не трогали** (заказчик / другая зона) |
| Jargon promote / Electron | **Не трогали** (заказчик) |

## 4. Совместимость

- CI Test matrix: **Python 3.11 + 3.12** (Package job по-прежнему только 3.12, без удлинения package).  
- **3.10** не в матрице: `requires-python = ">=3.11"`.  
- Clean install: `scripts/verify_clean_install.py` (кроссплатформенно; в CI — light: ruff+import; полный pytest через `JAZZ_CLEAN_INSTALL_PYTEST=1` / локально).

## 5. CLI-справочник

Ранее сверен с `--help` (раунд 1). Раунд 2: без новых флагов в доке.

## 6. Коммиты

Раунд 1: `555570c`…`fee9fbe`. Раунд 2 (на `main`): `47a5ad1`…`913d515` — coverage floors + mutmut + matrix 3.11/3.12 + follow-up fixes/tests.
