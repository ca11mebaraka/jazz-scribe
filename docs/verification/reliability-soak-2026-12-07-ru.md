# Надёжность soak / chaos — 2026-12-07

Проверки перед утренними живыми конференциями. Среда: mock ASR + офлайн/ускоренные сценарии (`chaos-soak`, `long-meeting` / 8 ч), без live Chromium/сети SaluteJazz. PR 118/119 (QA use-cases) не трогали; кейсы из `docs/test-cases-use-cases-ru.md` не дублировали. Теги/релизы не создавали.

## Что гоняли

### Круг 1 (до #145)

| Прогон | Параметры | Результат |
|--------|-----------|-----------|
| Resilience pytest (ключевые фиксы) | JSONL/md heal, watchdog, WAV resume, log append, roster seed, deferred disk-only | PASS |
| `run_seed_matrix` nightly | seeds `1,8,21`, `ci_short` | 3/3 PASS |
| `run_chaos_soak` 3 ч уск. | seeds `1,2,3,5,8,13,21,34`, speakers=6 | 8/8 PASS |
| `run_long_meeting_scenario` | hours=4 | PASS: `rss_growth_mb=0.0`, artifacts ≈1.6 MiB, `log_rotated` |

### Круг 2 (после #150–#155) — регрессия на `main`

| Прогон | Параметры | Результат |
|--------|-----------|-----------|
| Fix suite pytest | serve-ingest SIGTERM, chat-id seed, ASR abandon, soft-cap, fsync, chaos disk/clock/8h + prior durability | 52 PASS |
| Nightly matrix | `1,8,21` ci_short | 3/3 PASS |
| Expanded chaos 3 ч | seeds `1,2,3,5,8,13,21,34,55,89` (DEFAULT_SEEDS), speakers=6 | 10/10 PASS |
| `run_eight_hour_scenario` | hours_requested=8, mock ASR | PASS: `rss_growth_mb=0.0`, artifacts ≈0.75 MiB, protocol+log_rotated |

Инварианты chaos: protocol собран, потеря аудио только с `asr_queue_overflow` в `events.jsonl`, нет зависших ASR worker после finish (grace ≤2 с на Windows), артефакты в лимите. Новые injectors: `disk_full`, `read_only_dir`, `clock_skew`, `low_ram`.

### Круг 3 — timed mock ASR / low RAM / extra seeds (#160)

| Прогон | Параметры | Результат |
|--------|-----------|-----------|
| EXTRA_SEEDS matrix | `144,233` ci_short | 2/2 PASS |
| `run_eight_hour_timed_mock` | hours=8, `asr_rtf=0.5` | PASS: protocol, `rss_growth≈0.6 MiB`, artifacts ≈0.88 MiB |
| injector `low_ram` | rss_high → deferred | covered in CHAOS_KINDS / soak |

### Круг 4 — Windows-риски через Linux-моки (#163–#166)

| Риск | Как проверено | Результат |
|------|---------------|-----------|
| Занятый файл / AV hold при `os.replace` и JSONL append | WinError 32 mock + backoff retry; orphan `*.tmp` cleanup | PASS (`test_windows_share_lock_retry`) |
| Ctrl+Break / закрытие консоли | `SIGBREAK` в `_install_stop_signals` (fake SIGBREAK на Linux) | PASS (`test_sigbreak_stop`); #164 |
| Два процесса на одной сессии | `exclusive_file_lock` (fcntl/msvcrt) + spawn multiprocessing | PASS (`test_cross_process_session_lock`); #165 |
| Длинные пути / пробелы / кириллица | near-MAX_PATH MeetingStore + self-check probe | PASS (`test_windows_long_path_edge`); #166 |
| Консоль cp866 / cp1251 | strict FakeStream.encode | PASS (round5 + morning_gap_round3); #166 |
| Остатки temp после обрыва | cleanup known atomic orphans on store open + after failed replace | PASS (share-lock suite); #163 |

Регрессия Windows-suite на `main` после merge: **21 PASS**. P0/P1 не открывались.

## Найдено и исправлено

| # | Проблема | PR | Статус |
|---|----------|----|--------|
| 1 | Truncated JSONL без `\n` → fuse строк при resume | [#122](https://github.com/ca11mebaraka/jazz-scribe/pull/122) | merged |
| 2 | Watchdog `ThreadPoolExecutor.shutdown(wait=True)` блокировал hang / exit | [#125](https://github.com/ca11mebaraka/jazz-scribe/pull/125) | merged |
| 3 | `StreamingWavWriter` reopen через `wb` затирал PCM | [#133](https://github.com/ca11mebaraka/jazz-scribe/pull/133) | merged |
| 4 | `transcript.md` / `chat.md` fuse без trailing `\n` | [#134](https://github.com/ca11mebaraka/jazz-scribe/pull/134) | merged |
| 5 | `open_rotating_log` открывал `"w"` и стирал лог &lt; max_bytes | [#135](https://github.com/ca11mebaraka/jazz-scribe/pull/135) | merged |
| 6 | `Roster` не сидил с диска → `rejoin_count`/история сбрасывались | [#136](https://github.com/ca11mebaraka/jazz-scribe/pull/136) | merged |
| 7 | Deferred/record держал полный PCM в RAM поверх `deferred_pcm/` | [#143](https://github.com/ca11mebaraka/jazz-scribe/pull/143) | merged |
| 8 | `serve-ingest` только Ctrl+C — SIGTERM без protocol | [#150](https://github.com/ca11mebaraka/jazz-scribe/pull/150) | merged |
| 9 | Pipeline chat-id dedupe не сидился при resume → повтор `/scribe` | [#151](https://github.com/ca11mebaraka/jazz-scribe/pull/151) | merged |
| 10 | После ASR timeout concurrent `transcribe`; `finish` join(600) молчал при живом worker | [#152](https://github.com/ca11mebaraka/jazz-scribe/pull/152) | merged (engine lock + `asr_worker_abandoned`) |
| 11 | Soft-cap рос, когда бюджет держал in-flight сегмент | [#153](https://github.com/ca11mebaraka/jazz-scribe/pull/153) | merged (+ grace wait hung-worker) |
| 12 | Atomic protocol/meta без `fsync` перед replace | [#154](https://github.com/ca11mebaraka/jazz-scribe/pull/154) | merged |
| 13 | Chaos: disk full / read-only / clock skew / 8 ч scenario | [#155](https://github.com/ca11mebaraka/jazz-scribe/pull/155) | merged |
| 14 | Timed mock ASR (`asr_rtf`), `low_ram` defer, EXTRA_SEEDS 144/233, 8 ч timed | [#160](https://github.com/ca11mebaraka/jazz-scribe/pull/160) | merged |
| 15 | Atomic replace / append без retry на WinError 32 (AV); orphan `*.tmp` | [#163](https://github.com/ca11mebaraka/jazz-scribe/pull/163) | merged |
| 16 | Ctrl+Break (`SIGBREAK`) не ставил graceful stop | [#164](https://github.com/ca11mebaraka/jazz-scribe/pull/164) | merged |
| 17 | Два процесса на одной папке: только thread lock | [#165](https://github.com/ca11mebaraka/jazz-scribe/pull/165) | merged |
| 18 | Слабые моки cp866/cp1251 + near-MAX_PATH / кириллица | [#166](https://github.com/ca11mebaraka/jazz-scribe/pull/166) | merged |

Публичные дефолты и CLI не меняли без необходимости. Каждый фикс — отдельный малый PR от `main` + reproducing test.

## Остаётся риском

1. **Abandoned daemon ASR threads** после watchdog timeout продолжают CPU до конца hang (CPython не убивает потоки). Engine lock сериализует следующие вызовы, но CPU/RSS hang-потока остаётся.
2. **`finish()` join(600)** при живом worker теперь помечает `asr_worker_abandoned` и **пропускает** deferred catch-up — протокол может быть неполным (явный warn). Полный drain сверх 600 с не делается.
3. **Живая сеть / Chromium / реальный GigaAM** не гонялись — только mock/offline (в т.ч. timed mock и Windows-моки). Оператору: `preflight` + weak-machine runbook перед залом.
4. **Синтетический low_ram** форсит deferred через alert-код; реальный OOM/OS reclaim на живой машине не моделируется.
5. **Windows console Ctrl-handler / job object kill** при закрытии окна не эмулируется полностью — покрыт путь SIGBREAK/SIGINT → тот же stop flag; жёсткий TerminateProcess без сигнала по-прежнему оставляет orphan tmp (heal на следующем open).

## Рекомендации к утру

- Держать `JAZZ_AUTO_DEFER_ASR=1` (default).
- При RTF/lag: `--asr-profile fast` / `--asr-low-memory`; смотреть `run_meta.json` (`asr_worker_abandoned`, `overflow_drop_count`).
- После аварии: тот же `meeting_id` — roster/WAV/log/markdown/chat-id heal на актуальном `main`.
- `serve-ingest` под systemd: SIGTERM теперь пишет protocol (как live); на Windows Ctrl+Break тоже ведёт в graceful finish.
- Portable zip: короткий путь установки (избегать MAX_PATH), исключения AV на `meetings/` и `runtime/`.

## Команды воспроизведения

```bash
python -m pytest tests/test_deferred_disk_only.py tests/test_cli_mocked_paths.py \
  tests/test_chat_id_resume_seed.py tests/test_asr_abandon_finish.py \
  tests/test_asr_softcap_inflight.py tests/test_atomic_fsync.py \
  tests/test_chaos_disk_clock_8h.py tests/test_chaos_soak_wave12.py \
  tests/test_windows_share_lock_retry.py tests/test_sigbreak_stop.py \
  tests/test_cross_process_session_lock.py tests/test_windows_long_path_edge.py -q

python - <<'PY'
from pathlib import Path
from jazz_scribe.chaos_soak import (
    run_chaos_soak, run_eight_hour_scenario, run_eight_hour_timed_mock,
    run_seed_matrix, NIGHTLY_SEEDS, DEFAULT_SEEDS, EXTRA_SEEDS,
)
root = Path("/tmp/reliability-soak")
assert run_seed_matrix(meetings_root=root/"n", seeds=NIGHTLY_SEEDS, hours=0.05, ci_short=True)["ok"]
assert run_seed_matrix(meetings_root=root/"x", seeds=EXTRA_SEEDS, hours=0.05, ci_short=True)["ok"]
for s in DEFAULT_SEEDS:
    assert run_chaos_soak(meetings_root=root/"c", seed=s, hours=3.0, speakers=6)["ok"], s
assert run_eight_hour_scenario(meetings_root=root/"e8")["ok"]
assert run_eight_hour_timed_mock(meetings_root=root/"e8t", asr_rtf=0.5)["ok"]
PY
```
