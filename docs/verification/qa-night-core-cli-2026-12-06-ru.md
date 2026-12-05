# Ночной QA: Python-ядро и CLI (2026-12-06)

Репозиторий: `ca11mebaraka/jazz-scribe` @ `main` (база **v0.1.21**, версию/теги не трогали).  
Область: Python-ядро + CLI. **Не трогали** `bridge/` и формулы метрик evals (SOVA/hillclimb — другая смена).

## 1. Покрытие (coverage)

| Срез | После раунда 2+ |
|------|-----------------|
| TOTAL (omit evals_*/tts_cli) | **~84.5–85%** |
| `cli` / `asr` / `protocol` / `postprocess` / `config` | все **≥85%** (CI gate) |

CI: `fail_under=70` + `scripts/check-critical-coverage.py` (≥85% critical).

## 2. Mutation testing (mutmut)

`scripts/run-mutmut-core.sh` — 362 killed / 286 survived (эквивалентные в основном).

## 3. Раунд 3 — evals runner / PowerShell / CLI UX

| Тема | Статус |
|------|--------|
| Evals history/streak/toml/corrupt/status | **Закрыто** |
| Pester update/package + ubuntu pwsh CI | **Закрыто** |
| CLI RU errors + `--debug` + exit codes | **Закрыто** |
| README quickstart verifier | **Закрыто** |

## 4. Раунд 4 — flakes / e2e / perf / privacy

| Тема | Что сделано |
|------|-------------|
| Flake hunt | `pytest-randomly` + `pytest-xdist`; **16+ seeds** green locally (`scripts/run-flake-hunt.sh`). Ingest tests marked `@pytest.mark.network`. |
| E2E mock | `tests/test_e2e_pipeline_mock.py` — simulate→protocol→artifacts, resume, idempotent second run; sockets banned |
| E2E GigaAM | `tests/test_e2e_gigaam_short.py` — short fixture; **skipped** без `gigaam`/`torch` extras |
| Perf budgets | `tests/test_perf_budgets.py` — cold `--help` (<1s local / <2.5s CI), lazy import (no torch/whisper), offline socket ban on mock simulate/protocol |
| Privacy | `tests/test_privacy_scrub.py` — scrub_secrets, run_meta/events без env secrets, no traceback dump without `--debug` |

## 5. Совместимость / tooling

- Matrix 3.11+3.12; Package 3.12; PowerShell job ubuntu.  
- Dev deps: `pytest-randomly`, `pytest-xdist` in `requirements/ci.txt` + `pyproject`.

## 6. Коммиты

Раунд 2: `47a5ad1`…`946eb07`. Раунд 3: `2e3a987`…`9bf7f36`. Раунд 4: см. git log на `main` после пуша.
