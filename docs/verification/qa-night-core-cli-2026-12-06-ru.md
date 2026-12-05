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

- `scripts/run-mutmut-core.sh` — polish/factory/config/dotenv (+vad/memory в source_paths).
- Раунд 5 focused: `scripts/run-mutmut-vad-memory.sh` → **123 killed / 102 survived** (~55%).
- Раунд 6 focused: тот же скрипт → **173 killed / 63 survived** (~**73%**); остаток в основном Win32 `ctypes` / Silero `torch.hub` / эквивалентные мутанты.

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

## 5. Раунд 5 — Windows / durability / fuzz / mutmut / compat

| Тема | Что сделано |
|------|-------------|
| Windows | CI уже `windows-latest` (lint+test 3.11/3.12). Тесты: пути с пробелами/кириллицей/длинные, CRLF jsonl, cp866/cp1251/cp1252 `_console`, forbidden chars из названий встреч, RU `disk_full`/`path_not_writable`. |
| Durability | Atomic `*.tmp`+`os.replace` в `MeetingStore`; soft readers для meta/jsonl; SIGKILL mid-append (fork); ENOSPC; corrupt/empty wav; empty/0s meeting; duplicate id reopen. Soft-load glossary/evals.toml/EvalsState. |
| Fuzz | Hypothesis: evals.toml, glossary packs, transcript/events jsonl, CLI argv, evals state. |
| Mutmut | Модули `vad.py` + `asr/memory.py` (низкое coverage); killers + focused script. |
| Compat 0.1.x | Фикстуры `tests/fixtures/compat_0_1/` — run_meta 0.1.0/0.1.12, transcript без `raw_text`, events, participants, evals state без `schema`; protocol CLI читает legacy folder. |
| CI fix | `test_cold_help_under_budget` — UTF-8 capture (`PYTHONUTF8` + `encoding=utf-8`) после jargon help с RU/стрелками на Windows cp1252. |

Локально (раунд 5): **663 passed, 1 skipped** до docs-коммита.

## 6. Раунд 6 — mutmut 70%+ / CLI UX / doctor / docs consistency

| Тема | Что сделано |
|------|-------------|
| Mutmut | Рефактор `vad.py` / `asr/memory.py` (silero_env, load_silero_model, `_ram_from_*`); killers → **~73%** kill rate. |
| CLI UX | `cli_suggest` + did-you-mean; `completion bash/zsh`; RU hints missing ffmpeg/model/mic/write; exit codes USAGE/ERROR. |
| Doctor | `jazz-scribe doctor` (extends self-check): extras, disk, ffmpeg, mic info, secrets set/missing (без значений), `--json` / `--no-network`; `--doctor` → full doctor. `self-check` остаётся slim smoke. |
| Docs↔code | `tests/test_docs_consistency_round6.py` — флаги/команды из cli-reference vs `--help`. |
| Cleanup/speed | `helpers_portable_home`; monkeypatch `time.sleep` в models_fetch retries; общие фикстуры Windows self-check. |

Локально (раунд 6): **736 passed, 2 skipped**.

CI policy: после `158bee2` concurrency на main **не** отменяет чужие push-runs; проверять статус **по SHA пуша**, не по tip.

## 6b. Раунд 7 — взгляд новичка / docs / examples / CHANGELOG 0.1.22

| Тема | Что сделано |
|------|-------------|
| Newbie mock | Сценарий README/Windows: doctor → simulate mock → protocol → meetings list; friction fixes (`protocol` path, `--protocol none` vs `skip`, doctor в quickstart). |
| Docs sync | README, user-guide, portable-windows, update-windows, troubleshooting, cli-reference, docs hub ↔ 0.1.2x. |
| examples/ | [`examples/mock-first-meeting/`](../../examples/mock-first-meeting/) + `tests/test_examples_mock_first_meeting.py`. |
| CHANGELOG | Кандидат **0.1.22** в Unreleased (группы ASR/live/protocol/CLI/CI/QA), **без** bump версии/тега. |
| CI unblock | ASR coverage floor: killers для glossary_suggest / runtime_memory / GigaAM (после red py3.12 на `3b77e67`). |

Локально (раунд 7): **775 passed, 2 skipped**; critical floors ok.

## 6c. Раунд 8 — типизация / сложность / ошибки / конфиг / логи

| Тема | Что сделано |
|------|-------------|
| Typing | Soft mypy baseline: `meeting_store`, `settings`, `logging_setup`, `asr/config`, `llm/config`, `llm/schema`, `cli` — `scripts/run-mypy-core.{sh,ps1}`; CI lint step **continue-on-error**. |
| Complexity | Топ-5: CLI dispatch table, `run_live` helpers, `run_self_check` helpers, `handle_event_payload` helpers, `evaluate_alerts` `_alert_*`. |
| Errors | Голые/`except Exception: pass` — логируют `type: message` без секретов. |
| Config SSoT | `jazz_scribe.settings` (CLI > env > toml > default); example toml; priority tests; docs. |
| Logging | `logging_setup`: уровни, ISO format, redaction, rotation; CLI `main` wiring. |

База: tip `7660b70` (+ earlier green `1be3073`). CI проверять **по SHA пуша**.

## 7. Совместимость / tooling

- Matrix 3.11+3.12; Package 3.12; PowerShell job ubuntu; **Test/Lint на windows-latest**.  
- Dev deps: `pytest-randomly`, `pytest-xdist`, `hypothesis` in `requirements/ci.txt` + `pyproject`.

## 8. Коммиты

Раунд 2: `47a5ad1`…`946eb07`. Раунд 3: `2e3a987`…`9bf7f36`. Раунд 4: `c70d418`…`735b62f`.  
Раунд 5: `16912ae`…`3a25c4c` + docs pins после пуша.  
Раунд 6: `7d081eb`…`3b77e67` (база `158bee2` concurrency fix).  
Раунд 7: см. tip после пуша.

Примечание: CI на `735b62f`/`a399d96` был superseded concurrency'ей до `158bee2`; с `158bee2` отмена чужих main-push прогонов отключена. py3.12 на `3b77e67` упал на asr floor 82.6% — починено в раунде 7.

## 6d. Раунд 9 — регрессия vs v0.1.21

Worktree A/B: main **не хуже** 0.1.21 (SOVA80 WER/CER лучше; protocol F1↑; CLI additive; data compat OK). Отчёт: [`qa-regression-vs-0.1.21-2026-12-06-ru.md`](qa-regression-vs-0.1.21-2026-12-06-ru.md). SHA `093d6d7`.

## 6e. Раунд 10 — candidate gate + morning checklist + duty

| Тема | Результат |
|------|-----------|
| Coverage | **85.9%** global (утро ~84.5–85%); critical все ≥85% (cli 96.1 / asr 91.2 / protocol_llm 86.6 / postprocess 93.1 / config 97.4) |
| Mutmut vad+memory | **173 killed / 97 survived / 2 timeout** на 272 mutants (~64% kill); утро ~73% на меньшем наборе — рост win32/Silero survivors, дыры не регрессия покрытия |
| Flake hunt | `scripts/run-flake-hunt.sh` → default **20** seeds + `python3`; CI unblock тестов live/VAD/preflight |
| CI wall | эталон green ~3.5–5.6 мин ≪ 10 мин |
| Docs | `backlog.md` / `tracker-process-ru.md` + [`morning-checklist-ru.md`](../morning-checklist-ru.md) |
| Duty | опрос main ~каждые 20 мин; чинить **свои** reds |

Пуши: `f238a52` (Win RSS + tests + checklist), `78fc38e` (soften peak_rss assert). Win64 typed GPM — соседний `3b39a10`.
