# Финальная синхронизация документации (2026-12-06)

**Воркер:** docs-final-sync · tip на момент отчёта — после коммита sync.  
**База ночи:** `git log --since="2026-12-05 21:00 UTC"` (~155 коммитов на `main`).  
**Версия пакета:** `pyproject` **0.1.21** (не поднималась). Кандидат **0.1.22** = `CHANGELOG` `[Unreleased]`.

## Что сделано

| Поверхность | Статус |
|-------------|--------|
| `docs/architecture/README.md` | CLI-список, GigaAM ≤25 s, settings SSoT, LLM/ADR 0012 + `hybrid_v2` |
| `docs/adr/*` | 0001–0012 без дыр; 0011 direct-push; 0012 protocol hybrid — в индексе |
| `CHANGELOG.md` `[Unreleased]` | 48 кГц, waves 10–12, long-gap +3.7 п.п., glossary +91 п.п. opt-in, hybrid_v2, torch pin / SHA256≠Authenticode |
| `docs/cli-reference-ru.md` | `doctor` / `preflight` / `chaos-soak` / `resilience-load` / `glossary suggest\|explain` + флаги ↔ `--help` |
| `docs/runbook/troubleshooting-ru.md` | preflight check id, 48 кГц, ASR-очередь/deferred, Windows RSS |
| `docs/runbook/README.md` + `chaos-soak-ru.md` + `release-windows-ru.md` | chaos / resilience / release / Authenticode note |
| `docs/runbook/user-guide-ru.md` | preflight, glossary explain/suggest, chaos-soak |
| `docs/backlog.md` | закрытое #52 wave11; новое: torch>2.5.1, Authenticode, packs default?, LLM≥3B, long-form +3.7 п.п. |
| `docs/README.md` | оглавление (ADR, chaos, release, morning, notes, sync) |
| `docs/release-notes/v0.1.22-ru.md` | sync highlights с ночным tip |

## Проверки

| Проверка | Результат |
|----------|-----------|
| `pytest tests/test_docs_cli_drift.py tests/test_docs_consistency_round6.py` | green после появления этого файла |
| CLI `--help` ↔ cli-reference | сверка `preflight` / `chaos-soak` / `doctor` / `glossary *` |
| ADR нумерация | 0001…0012 подряд |
| `pyproject` version | **0.1.21** (без bump) |

## Ночной срез (кратко)

Ключевые темы в log: 48 кГц resample; preflight/doctor/chaos-soak; glossary packs bench; SOVA robustness/long-gap; protocol rounds 8–10 + hybrid_v2; Windows RSS; Release dry-run / deps audit; CI duty greens.

## Не трогали

Код продукта (кроме уже существующих docstrings в tip). Тег / bump 0.1.22 / Authenticode / torch bump — утро / заказчик.

## Push policy

Прямой push в `main` (PR create 403, ADR 0011). Перед push: `git pull --rebase` + зелёный CI на tip.
