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
| Lint | 28–51 с | cancelled; ruff I001/F401/E501 (`3720c40`/`1be3073`) | закрыто `c793c86`/`3539758` |
| Test (py3.11) | ~124–154 с | doctor → ImportError → protocol/CLI fails после ~00:37 | companion |
| Test (py3.12) | ~182–216 с (green ~182–203) | asr cov; затем protocol golden + CLI help | + cov/bridge |
| Test (py3.13) | ~128–138 с (green) | ImportError; затем те же protocol/CLI fails | companion |
| PowerShell (pwsh) | 8–15 с | почти всегда success | Ubuntu |
| Package (SkipGigaAM) | 79–84 с (green) | skipped при fail Test | только push |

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
| 47571500387 | a92b02b | 00:29 | (частичный ruff) | — |
| 47571612485 | 3539758 | 00:30 | **success** (3.11/3.12/3.13 + Package) | 272 с |
| 47571633980 | 178e602 | 00:31 | **success** | 286 с |
| 475717…–475723… | … | 00:32–00:38 | failure (волна) | — |
| 47572469530 | 09a62d4 | 00:40 | failure (protocol+CLI) | 219 с |
| 47572549729 | eb99fe0 | 00:40 | failure (protocol+CLI) | 172 с |
| 47572586748 | 50560c3 | 00:41 | failure (protocol+CLI, все py) | 174 с |
| 47572724063 | fde7892 | 00:42 | failure py3.12 (те же тесты) | — |
| 475728…–475733… | … | 00:44–00:49 | failure (хвост protocol/CLI / live) | ~190–233 с |
| 47573523571 | f36b581 | 00:51 | failure | 219 с |
| 47573539601 | 08aa27e | 00:51 | failure | 218 с |
| 47573612412 | 9cd57cf | 00:52 | failure | 221 с |
| 47573817856 | f238a52 | 00:54 | failure — только `peak_rss_mb is None` (Win) | 193 с |
| 47574294420 | 3b39a10 | 00:59 | failure (peak_rss / хвост) | 286 с |
| 47574377733 | b4abc47 | 01:00 | failure | 345 с |
| 47574592877 | 78fc38e | 01:02 | failure **Package** (gigaam/preflight) | 379 с |
| 47574642028 | b827c94 | 01:03 | failure **Package** | 380 с |
| 47574982919 | 3946f65 | 01:06 | failure **Package** (Test green) | 364 с |
| 47575512537 | 36a2c64 | 01:12 | **success** (Package 93 с) | 396 с |
| 47576218014 | 6470000 | 01:19 | **success** (Package 93 с) | 391 с |
| 47576258277 | 08b58ae | 01:19 | **success** (Package 79 с) | 366 с |
| 47577250383 | d4d3e91 | 01:30 | **success** | 331 с |
| 47577429686 | ebb981f | 01:32 | **success** (Package 67 с) | 362 с |
| 47577501637 | a5a1236 | 01:32 | failure Lint+py3.12 (ruff F401 EXIT_*) | 262 с |
| 47577915365 | c7c2c76 | 01:37 | **success** (Package 91 с; F401 fixed) | 339 с |
| 47578676722 | eb4847f | 01:45 | **success** (Package 78 с) | 398 с |
| 47579863249 | 63a5256 | 01:58 | **success** (Package 92 с) | 406 с |
| 47580021831 | 7d72c17 | 02:00 | **success** (Package 102 с) | 367 с |
| 47581427623 | 82a3cef | 02:15 | **success** (Package 79 с) | 366 с |
| 47581739694 | 2aca2f0 | 02:18 | **success** (Package 87 с; py3.12 215 с) | 308 с |
| 47582798882 | d946e0a | 02:30 | failure **Test py3.13** (`test_async_idle_gap_not_counted_as_queue_lag` 0.398&lt;0.2); 3.11/3.12/Lint/pwsh green; Package skipped | 296 с |
| 47583989995 | 90e8ef2 | 02:44 | **success** (flake harden) | 388 с |
| 47584117898 | 9c70419 | 02:45 | **success** | 371 с |

### Опрос ~00:30 MSK

- Doctor flake после `cbf8380` не воспроизводится на зелёных companion job.
- Новые красные: (1) гонка ASR-тестов vs `gigaam_engine` symbols; (2) **critical ASR coverage 82.6% &lt; 85%**; (3) ruff — закрыт воркерами.

### Опрос ~00:45 MSK

- **Зелёные эталоны с матрицей 3.13:** `3539758` / `178e602` — wall ~4.5–4.8 мин (py3.12 ~182–203 с + Package ~79–84 с). Цель &lt;10 мин подтверждена.
- Снова красный tip после protocol/live волн: `heldout` / `g12_slips` / CLI help. Владельцы protocol + CLI.

### Опрос ~01:00 MSK

- Protocol/CLI suite fails на свежем tip **не воспроизводятся** (закрыты владельцами).
- Текущий единственный красный: `tests/test_run_meta_asr_metrics.py::test_finish_writes_median_rtf_and_cpu_threads` — `peak_rss_mb` остаётся `None` на Windows runners (`f238a52`).
- На tip уже `3b39a10` (typed Win64 `GetProcessMemoryInfo` + tests) — ждём прогон; дежурный не дублирует (область ASR/runtime_memory, фикс уже в полёте).

## Действия дежурного

1. Починить flake dual_join / doctor — сделано (`cbf8380`).
2. Матрица 3.11–3.13 + ускорение — сделано в том же коммите.
3. Опрос `list_workflow_runs` ~каждые 15 мин до утра; при новом красном — triage / минимальный фикс или эскалация владельцу через координатора.
4. Dry-run Release через API по-прежнему **403** — утром нужен клик в UI Actions → Release → `dry_run=true`.
5. Дочистка ruff после `a92b02b` — параллельно закрыта воркерами `c793c86` / `3539758`.
6. Эскалация ASR coverage (закрыто зелёным `3539758`+).
7. Эскалация ~00:45 protocol/CLI — похоже закрыта к ~01:00.
8. ~01:00: мониторим `3b39a10` (peak_rss Win); не дублируем фикс.

### Инцидент Package (~01:10 MSK) — блокер релиза 0.1.22

| Симптом | Причина | Фикс |
|---------|---------|------|
| `--self-check` FAIL: gigaam missing in portable runtime | CI zip собирается с `-SkipGigaAM`; `package-windows.ps1` ставит `JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM=1` только в своём шаге, а verify step в `ci.yml` — без env | В verify: `$env:JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM=1` (полный GigaAM остаётся в `release.yml`) |
| live smoke: нет `"Missing required secrets"`, есть RU `FAIL [env_sdk] JAZZ_SDK_KEY` | После preflight (волны 10–12) `live` падает на preflight до English secrets banner | В verify (CI + Release): `$env:JAZZ_SKIP_PREFLIGHT=1`, чтобы сохранить проверку ASR→secrets |

SHA фикса: `36a2c64`. Прогон CI `47575512537`: **Package success 93 с** (весь workflow success; wall ~ py3.12 297 с + Package 93 с ≈ 6.5 мин &lt; 10).

### Опрос ~01:19 MSK

- Новых недиагностированных красных нет: `36a2c64` зелёный; `6470000` (docs) in_progress.
- Job-таблица: Lint ~43 с, Test 3.11/3.13 ~165–169 с, Test 3.12 ~297 с, Package ~93 с, pwsh ~12 с.

### Опрос ~01:30 MSK

- Три зелёных подряд: `36a2c64` → `6470000` → `08b58ae` (Package 79–93 с). Новых красных нет.
- Типичные job: Lint 34–47 с, Test 3.11/3.13 ~159–169 с, Test 3.12 ~282–297 с, Package 79–93 с, pwsh ~10–12 с. Wall ~6–6.5 мин.

### Опрос ~01:45 MSK

- Краткий красный `a5a1236`: ruff F401 unused `EXIT_ERROR`/`EXIT_USAGE` в `test_cli_negative_paths_ru` (Lint + clean-install на py3.12). Закрыт владельцем QA/CLI: `c7c2c76`. Tip зелёный, Package 91 с.
- Дежурный не дублировал (уже починено к опросу).

### Опрос ~02:00 MSK

- После F401: зелёные `c7c2c76` → `eb4847f` (Package 78–91 с). Новых красных нет.
- Tip `63a5256` (docs) in_progress. Wall последних success ~5.5–6.6 мин.

### Опрос ~02:15 MSK

- Зелёные держатся: `63a5256` / `7d72c17` (Package 92–102 с). Новых красных нет.
- Job: Lint ~42–48 с, Test 3.11/3.13 ~136–174 с, Test 3.12 ~260–315 с, Package ~78–102 с. Wall ~6–6.8 мин.

### Опрос ~02:30 MSK

- Зелёные: `82a3cef` / `2aca2f0` (Package 79–87 с). Новых красных нет.
- Wall на `2aca2f0` ~5.1 мин (py3.12 215 с) — лучше обычных ~6+ мин.

### Опрос ~02:40–02:45 MSK

- Tip `d946e0a` (docs duty poll): **py3.13** red — `tests/test_async_queue_lag_idle.py` flake на Windows (`max_queue_lag_seconds=0.398`, порог 0.2). 3.11/3.12 зелёные → тайминг/scheduling, не регресс метрик.
- Фикс уже на tip: `90e8ef2` (ждать drain, idle 1.0 с, assert &lt; idle/2). CI in_progress; дежурный не дублировал.

### Опрос ~03:00 MSK

- Tip зелёный: `90e8ef2` / `9c70419` (Package ок). Новых красных нет.
- Параллельно: аудит зависимостей, черновик release notes 0.1.22, статический разбор Release/updater → `docs/verification/qa-deps-audit-…`, `docs/release-notes/v0.1.22-ru.md`, `qa-release-workflow-static-…`.

### Опрос ~03:15 MSK

| Run | SHA | Итог | Причина |
|-----|-----|------|---------|
| 47586207821 | `5f9dab8` | failure | py3.13: docs drift `--chat` + disk_util `follow_symlinks` INTERNALERROR |
| 47586247492 | `058fb92` | failure | py3.13: только `boom_stat` / `follow_symlinks` (docs drift уже закрыт) |
| 47586457414 | `57ea54a` | failure | Lint E501 (`hybrid_v2.py:54`, `test_protocol_round10…:102`); py3.13 ещё red до `efd6985` |
| tip | `efd6985` | in_progress | фикс `follow_symlinks` в monkeypatch; E501 ещё на tip → дежурный чинит |

Тривиальный Lint: wrap E501 в `hybrid_v2` + test (без смены логики hybrid_v2) → `cf506f9`.

### Опрос ~03:20 MSK

- Tip `cf506f9` **success** (run `47586789815`): Lint + py3.11/3.12/3.13 + pwsh + Package. Wall ~5–6.5 мин (в лимите &lt;10).
- Закрыты: `follow_symlinks` (`efd6985`) + E501 (`cf506f9`). Новых открытых красных нет.

### Опрос ~03:30 MSK

- Зелёные: `cf506f9` (361 с) → `eb58d38` (341 с; Lint 54 / py3.11 149 / py3.12 272 / py3.13 155 / Package 64 / pwsh 13).
- Старые красные `5f9dab8`…`efd6985` уже диагностированы; **новых** fails нет.
- Tip `747acd2` (docs sync) in_progress; Lint+pwsh уже success.

### Опрос ~03:45 MSK

- Зелёные подряд: `747acd2` (358 с) → tip `2e1a1d6` (409 с). Новых красных нет.
- Wall по-прежнему ~6–7 мин &lt; 10.

### Опрос ~04:00 MSK

- Tip `302e9e9` **success** (351 с). Новых красных нет; зелёная серия с `cf506f9`.

### Опрос ~04:15 MSK

- Tip `fe6882d` **success** (409 с). Новых красных нет.

### Опрос ~04:30 MSK

- Tip `7809f94` **success** (375 с). Новых красных нет; зелёная серия держится.

### Опрос ~04:45 MSK

| Run | SHA | Итог | Причина |
|-----|-----|------|---------|
| 47593934722 | `c9a316a` | failure | docs CLI drift: `--threads` (weak-machine / `measure_gigaam_cpu_rtf.py`) |
| 47593999817 | `35a6f34` | failure | то же `--threads` |
| tip | `82e5bb3` | **success** (352 с) | allowlist `--threads` в `NON_CLI_FLAGS` |

Дежурный не дублировал — фикс уже на tip; матрица + Package зелёные.


### Опрос ~05:00 MSK

| Run | SHA | Итог | Причина |
|-----|-----|------|---------|
| 47594969835 | `fcdca68` | failure py3.12 | Hypothesis `test_events_roundtrip` DeadlineExceeded (200 ms) — flake |
| 47595091880 | `cd45f20` | failure | protocol probe/manifest (wave probe-v5) |
| 47595456021 | tip `e331acb` | failure все Test | `test_probe_*_not_perfect` assert 1.0&lt;0.95; `test_manifest_v7_roles_and_burned_v2` |

Эскалация **protocol** владельцу (extractive/ITN/probe-v5–v6). Дежурный: flake deadline `test_events_roundtrip` → 800 ms; protocol не трогал.


### Опрос ~05:15 MSK

| Run | SHA | Итог | Причина |
|-----|-----|------|---------|
| 47595978550 | `90da6b7` | failure | ещё protocol honesty + др. Hypothesis (до фикса владельца) |
| 47596161584 | `8f4e61b` | failure | protocol gates поправлены; остался flake/ruff хвост |
| 47596522714 | `b40f732` | failure py3.13 | `test_events_jsonl_never_raises` DeadlineExceeded 200 ms |
| tip | `49ad645` | failure py3.12 | `test_events_roundtrip` всё ещё 1.9 s &gt; 800 ms |
| tip+ | `6e5d126` | in_progress | `deadline=None` на весь round10 + capped max_examples |

Protocol owner закрыл honesty/manifest (`8f4e61b`). Hypothesis whack-a-mole закрывает tip (`6e5d126`); дежурный не дублировал.


### Опрос ~05:30 MSK

- `6e5d126` **success** (315 с; Hypothesis `deadline=None`) — flake round10 закрыт.
- `d74703c` failure py3.12: `test_tcp_peer_reset_does_not_print_traceback` — logging handler печатает Traceback при DEBUG disconnect (Win).
- Tip `13fc88a` **success** (411 с, Package ок); дежурный не дублировал.


### Опрос ~05:45 MSK

- Зелёные: `13fc88a` (411 с) → `28e1e9d` (402 с) → `4ae07c4` (425 с). Новых красных нет.
- Tip `78f4453` (docs protocol benches) in_progress.


### Опрос ~06:00 MSK

- Tip `cdf7079` **success** (405 с). Зелёная серия с `13fc88a`/`6e5d126`. Новых красных нет.
- Wall ~6.5–7 мин &lt; 10.


### Опрос ~06:15 MSK

- Tip lineage green: `62782aa` success (404 с). Новых красных нет.
- In flight: `8ed62fb` / `476be26` (glossary docs cleanup).


### Опрос ~06:30 MSK

- Зелёные: `9da1c3f` (370 с) / `476be26` (445 с). Новых красных нет.
- Tip `ddceda5` (ASR pause-snap docs) in_progress; ASR-логику дежурный не трогает.


### Опрос ~06:45 MSK

- Tip `350abd8` **success** (347 с). `ddceda5` (pause-snap) тоже success (391 с). Новых красных нет.
- До утра (~07:00) — финальный morning summary на следующем опросе.


### Опрос ~07:00 MSK — конец дежурства

- Tip `00c2afc` **success** (304 с). Зелёная серия с ~05:25 непрерывна (после ingest/Hypothesis).
- Таймер `ci-duty-main-poll` снят.

## Morning summary (Europe/Moscow)

### Итог ночи

| Тема | Статус |
|------|--------|
| Matrix 3.11/3.12/3.13 + Package | держится; wall типично **~5–7 мин** (&lt;10) |
| Tip на 07:00 | `00c2afc` green |
| Release UI dry-run | **ещё нужен** (API 403) |
| Torch bump | ветка `cursor/torch-bump-2.13-ca2f` + [`qa-torch-bump-2026-12-06-ru.md`](qa-torch-bump-2026-12-06-ru.md) — **hold** для заказчика |

### Что чинил дежурный (main, малые коммиты)

- dual_join / doctor HOME isolation + matrix ускорение (ранее ночью)
- Package smoke env (`ALLOW_MISSING_GIGAAM` / `SKIP_PREFLIGHT`)
- ruff E501 hybrid_v2; Hypothesis deadline → затем владельцы довели до `deadline=None`
- docs duty polls

### Эскалации / чужие фиксы (не трогали ASR/protocol/bridge/glossary логику)

| Инцидент | Владелец / исход |
|----------|------------------|
| docs drift `--threads` | tip `82e5bb3` NON_CLI_FLAGS |
| protocol probe honesty 1.0&lt;0.95 / manifest v7 | protocol `8f4e61b` |
| Hypothesis round10 Win flakes | `6e5d126` deadline=None |
| ingest peer-RST Traceback | `13fc88a` |
| ASR pause-snap | ASR owner (зелёный CI) |

### Открыто для утра / заказчика

1. UI Actions → Release → `dry_run=true`.
2. Решение по merge torch 2.13.0 (+ GigaAM git 1.0.0).
3. Опционально Authenticode (SHA256≠подпись).

Дежурство CI на ночь **закрыто** (~07:00 MSK).
