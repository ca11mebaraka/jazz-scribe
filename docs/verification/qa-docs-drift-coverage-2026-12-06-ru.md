# QA: дрейф docs ↔ CLI + architecture + coverage gaps (2026-12-06)

## Scope

Ночной QA core/CLI (без bridge / SOVA metric tuning):

1. Автотест дрейфа документации против реального argparse `--help`
2. Актуализация `docs/architecture/*` (RU snapshot)
3. Осмысленные тесты для слабых модулей (&lt;85% на срезе coverage)

## Docs drift

Новый тест: [`tests/test_docs_cli_drift.py`](../../tests/test_docs_cli_drift.py).

| Проверка | Что сверяет |
|----------|-------------|
| Команды | `jazz-scribe <cmd>` в README / runbook / architecture / cli-reference ∈ `TOP_LEVEL_COMMANDS` + nested help |
| Флаги | `--flag` из тех же docs ∈ объединённому `--help` (включая launcher aliases `--doctor` / `--fetch-models` / …) |
| Allowlist | pip / release scripts / Playwright / bridge (`--zip`, `--mute-audio`, `--connect-attempts`, …) |
| Ссылки | относительные markdown-ссылки в `docs/**` + корневой `README.md` |

Существующий [`tests/test_docs_consistency_round6.py`](../../tests/test_docs_consistency_round6.py) оставлен (cli-reference + dry examples).

## Architecture

Обновлено:

- полный список CLI-команд (doctor / preflight / glossary / stress-* / chaos-soak / …)
- GigaAM longform: default 20 s / 0.5 s ov / ±1 s pause-snap, hard-clamp ≤25 s (код `gigaam_engine.py`, ADR-0015)
- settings: `CLI > env > toml > default`, `config/jazz-scribe.toml`, watchdogs / disk / glossary

## Coverage gaps (meaningful)

Срез `coverage` по core (без selftest/jev/llm/live): слабые места закрыты точечными unit-тестами, не «ради цифры»:

| Модуль | Тесты | Зачем |
|--------|-------|-------|
| `watchdog.py` | `test_watchdog_unit.py` | env parse / timeout=0 / WatchdogTimeout |
| `disk_util.py` | `test_disk_util_edges.py` | invalid params + OSError на stat/replace |
| `secret_scrub.py` | `test_secret_scrub_unit.py` | argv / mapping / scan / titles |
| `cpuinfo.py` | `test_cpuinfo.py` | Win32 PowerShell/WMIC helpers |
| `asr/language_router.py` | `test_language_router_unit.py` | ru-RU tags, default lang, set_profile |

## Результат

Локально: новые тесты green. Пуш в `main` при зелёном CI tip. Package / SOVA не трогали.
