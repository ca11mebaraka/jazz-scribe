# Дежурство CI — 2026-12-06 (ночь → утро, Europe/Moscow)

База: `main` после CI/security hygiene и репетиции 0.1.22.  
Правила: мелкие коммиты; не трогать ASR-параметры / protocol / bridge / glossaries (кроме изоляции env в selftest dual_join); без bump версии / тегов / PR (403).

## Статус на старт дежурства (~00:15 MSK)

- Concurrency уже починен (`ci-…-${{ pr || sha }}`, cancel только на PR) — коммит `158bee2`.
- Красные прогоны на `d22296e` / `158bee2` / `a02ea0f`: **Test (py3.11/3.12)**.
- Зелёный эталон до волны отмен: `9bf7f36` (~3.7 мин wall) и `946eb07` (~3.4 мин).

## Виновник красного Test

| Поле | Значение |
|------|----------|
| Симптом | `tests/test_release_checklist.py::test_doctor_alias_runs_self_check` → returncode 1, `missing bridge package: …/pytest-…/test_run_dual_join_timeout_…/bridge/package.json` |
| Корневая причина | `run_dual_join` делал `os.environ.setdefault("JAZZ_SCRIBE_HOME", …)` в **родительском** процессе; pytest-randomly ставил doctor после dual_join timeout → subprocess `doctor` смотрел во временный home |
| Виновный код | `src/jazz_scribe/selftest/dual_join.py` (не ASR/protocol) |
| Владелец области | CI / selftest (дежурный починил сам — тривиально, логика продукта для child env сохранена) |
| Фикс | `55abfba` (после rebase на актуальный main): HOME только в `merged` env ребёнка; doctor-тест снимает `JAZZ_SCRIBE_HOME`; матрица 3.13 + ускорение |

Ранее за ночь также был `test_cold_help_under_budget` (TypeError / None stdout) на `24b8f2b` — уже закрыт харденом в `41e0fbc`.

## Матрица CI после фикса

| Ось | Было | Стало |
|-----|------|-------|
| Python | 3.11, 3.12 | **3.11, 3.12, 3.13** |
| Тяжёлые шаги (cov, bridge npm, selftest, evals, load-sim, clean-install, audit) | на 3.11 и 3.12 | **только 3.12** |
| Lint Node setup | был (не использовался) | **убран** |
| Package / SkipGigaAM | всегда после зелёных job | **только `push` (main)**; на PR zip smoke пропускается; полный GigaAM по-прежнему только `release.yml` |
| ОС | Windows (Python/Package), Ubuntu (Pester) | без изменений — продукт Windows-first; доп. Ubuntu Python раздул бы минуты без выигрыша wall |

## Цель wall &lt; 10 мин

Эталон зелёного wall (max параллельных + Package):

| Run | SHA | Wall (MSK) | Итог |
|-----|-----|------------|------|
| 47568563273 | `9bf7f36` | ~224 с (~3.7 мин) | success |
| 47568188638 | `946eb07` | ~203 с (~3.4 мин) | success |

**Вывод:** цель &lt; 10 мин уже выполняется на зелёных прогонах. Ускорения снижают нагрузку матрицы и PR (без Package), не ломая gate на main.

## Таблица job / время / падения за ночь

Времена — длительность job (не queue). Падения/отмены с ~23:48 MSK 2025-12-05 до ~00:18 MSK 2026-12-06.

| Job | Типичное время (зелёный) | Падения / отмены за ночь | Комментарий |
|-----|--------------------------|---------------------------|-------------|
| Lint | 30–56 с | cancelled (старый concurrency); **ruff** на `3720c40`/`1be3073` (I001/F401/E501) | частично закрыто `a92b02b` + дочистка дежурного |
| Test (py3.11) | ~100–117 с / companion ~154 с | doctor flake → ImportError `_CHUNK_SAMPLES` (гонка ASR-тестов) | pytest без cov |
| Test (py3.12) | ~100–173 с | doctor flake; затем **asr coverage 82.6% &lt; 85%** (`3758813`, `fb227aa`) | только здесь critical floors |
| Test (py3.13) | ~116–122 с | ImportError на ранних SHA; green на `3758813`/`fb227aa` | companion OK |
| PowerShell (pwsh) | 8–16 с | почти всегда success | Ubuntu |
| Package (SkipGigaAM) | 74–90 с | skipped при fail Test | только push |

### Прогоны workflow CI (main), фрагмент ночи

| Run | SHA | MSK | Итог | Wall |
|-----|-----|-----|------|------|
| 47568563273 | 9bf7f36 | 23:59 | success | 224 с |
| 47568188638 | 946eb07 | 23:55 | success | 203 с |
| 47569067273 | 24b8f2b | 00:04 | failure (cold help / др.) | 91 с |
| 47569314528…47569982222 | … | 00:07–00:13 | **cancelled** (старый concurrency) | — |
| 47570034493 | d22296e | 00:14 | failure (doctor) | 174 с |
| 47570081638 | 158bee2 | 00:15 | failure (doctor) | 155 с |
| 47570310411 | a02ea0f | 00:17 | failure (doctor) | 47 с |
| 47570464677 | cf389d1 | 00:19 | failure (ImportError `_CHUNK_SAMPLES` в ASR tests) | 47 с |
| 47570856358 | 3758813 | 00:22 | failure (**asr cov 82.6%** на py3.12; 3.11/3.13 green) | 179 с |
| 47570901133 | c104f9a | 00:23 | failure (все Test) | 43 с |
| 47571240796 | fb227aa | 00:27 | failure (asr cov 82.6% py3.12; 3.11/3.13/Lint/pwsh green) | 158 с |
| 47571399269 | 3720c40 | 00:28 | Lint ruff (in flight / fail) | — |
| 47571464407 | 1be3073 | 00:29 | Lint ruff | — |
| 47571500387 | a92b02b | 00:29 | in_progress (частичный ruff-fix) | — |

### Опрос ~00:30 MSK

- Doctor flake после `cbf8380` не воспроизводится на зелёных companion job.
- Новые красные: (1) гонка ASR-тестов vs `gigaam_engine` symbols; (2) **critical ASR coverage 82.6% &lt; 85%** — владелец **ASR** (не тривиально снижать floor / трогать ASR без их фикса); (3) остаточный ruff в `test_examples_mock_first_meeting` / `test_asr_coverage_round7` — чинит дежурный.

## Действия дежурного

1. Починить flake dual_join / doctor — сделано (`cbf8380`).
2. Матрица 3.11–3.13 + ускорение — сделано в том же коммите.
3. Опрос `list_workflow_runs` ~каждые 15 мин до утра; при новом красном — triage / минимальный фикс или эскалация владельцу через координатора.
4. Dry-run Release через API по-прежнему **403** — утром нужен клик в UI Actions → Release → `dry_run=true`.
5. Дочистка ruff после `a92b02b` — параллельно закрыта воркерами `c793c86` / `3539758` (дежурный не дублировал).
6. **Эскалация:** ASR coverage floor 82.6% &lt; 85% на py3.12 — владельцу ASR / night ASR worker (не снижаем floor сами).

## Открыто на утро

- Зелёный CI на tip после ruff + ASR coverage.
- UI dry-run Release.
- Обновлять эту таблицу по итогам ночных опросов.
