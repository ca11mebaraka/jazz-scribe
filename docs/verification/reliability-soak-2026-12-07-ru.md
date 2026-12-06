# Надёжность soak / chaos — 2026-12-07

Проверки перед утренними живыми конференциями. Среда: mock ASR + офлайн/ускоренные сценарии (`chaos-soak`, `long-meeting`), без live Chromium/сети SaluteJazz. PR 118/119 (QA use-cases) не трогали; кейсы из `docs/test-cases-use-cases-ru.md` не дублировали.

## Что гоняли

| Прогон | Параметры | Результат |
|--------|-----------|-----------|
| Resilience pytest (ключевые фиксы) | JSONL/md heal, watchdog, WAV resume, log append, roster seed, deferred disk-only | PASS |
| `run_seed_matrix` nightly | seeds `1,8,21`, `ci_short`, hours=0.05 | 3/3 PASS |
| `run_chaos_soak` 3 ч уск. | seeds `1,2,3,5,8,13,21,34`, speakers=6 | 8/8 PASS |
| `run_long_meeting_scenario` | hours=4, audio_budget≈2 мин | PASS: `rss_growth_mb=0.0`, `artifact_bytes≈1.6 MiB` (&lt;64 MiB cap), `log_rotated=True`, `lost_audio_seconds=0`, catch-up deferred |
| Точечные зонды | empty ASR text; 60 с utterance; 32 спикера; slow ASR → overflow→deferred; повторные ASR crash; Ctrl+C/SIGTERM→protocol (live path) | OK на mock |

Инварианты chaos: protocol собран, потеря аудио только с `asr_queue_overflow` в `events.jsonl`, нет зависших ASR worker после finish, артефакты в лимите.

## Найдено и исправлено

| # | Проблема | PR | Статус |
|---|----------|----|--------|
| 1 | Truncated JSONL без `\n` → fuse строк при resume | [#122](https://github.com/ca11mebaraka/jazz-scribe/pull/122) | merged |
| 2 | Watchdog `ThreadPoolExecutor.shutdown(wait=True)` блокировал hang / exit | [#125](https://github.com/ca11mebaraka/jazz-scribe/pull/125) | merged |
| 3 | `StreamingWavWriter` reopen через `wb` затирал PCM | [#133](https://github.com/ca11mebaraka/jazz-scribe/pull/133) | merged |
| 4 | `transcript.md` / `chat.md` fuse без trailing `\n` | [#134](https://github.com/ca11mebaraka/jazz-scribe/pull/134) | merged |
| 5 | `open_rotating_log` открывал `"w"` и стирал лог &lt; max_bytes | [#135](https://github.com/ca11mebaraka/jazz-scribe/pull/135) | merged |
| 6 | `Roster` не сидил с диска → `rejoin_count`/история сбрасывались | [#136](https://github.com/ca11mebaraka/jazz-scribe/pull/136) | merged |
| 7 | Deferred/record держал полный PCM в RAM поверх `deferred_pcm/` | [#143](https://github.com/ca11mebaraka/jazz-scribe/pull/143) | merged (disk-only + catch-up reload) |

Публичные дефолты и CLI не меняли без необходимости. Каждый фикс — отдельный малый PR от `main` + reproducing test.

## Остаётся риском (не блокирует mock-soak)

1. **Abandoned daemon ASR threads** после watchdog timeout продолжают CPU до конца hang (потоки в CPython не убиваются). После non-block watchdog возможен concurrent re-entry в non-thread-safe engine — сериализация ASR не добавлена.
2. **`finish()` join(600)** при очень медленном backlog может вернуть управление при ещё живом worker → protocol/transcript race (live path). На mock с быстрым ASR не воспроизводится как fail.
3. **`serve-ingest`**: только `KeyboardInterrupt`, нет SIGTERM→finish/protocol (в отличие от `live.py`).
4. **Pipeline chat-id dedupe** не сидится с диска при resume → теоретический повтор `/scribe` команд при replay того же `message_id`.
5. **Atomic protocol/meta** без `fsync` перед replace — редкий риск потери при power-loss сразу после Ctrl+C.
6. **Живая сеть / Chromium / реальный GigaAM** этой ночью не гонялись — только mock/offline. Оператору: `preflight` + weak-machine runbook перед залом.

## Рекомендации к утру

- Держать `JAZZ_AUTO_DEFER_ASR=1` (default): лучше deferred + catch-up, чем silent drop.
- При RTF/lag: `--asr-profile fast` / `--asr-low-memory`; смотреть `run_meta.json`.
- После аварии: тот же `meeting_id` — roster/WAV/log/markdown heal на актуальном `main`.
- Не полагаться на `serve-ingest` под systemd SIGTERM без обёртки (использовать live CLI).

## Команды воспроизведения

```bash
python -m pytest tests/test_deferred_disk_only.py tests/test_data_resilience_round5.py \
  tests/test_watchdog_unit.py tests/test_wave7_resilience.py \
  tests/test_disk_log_rotation.py tests/test_roster_and_store.py -q

python - <<'PY'
from pathlib import Path
from jazz_scribe.chaos_soak import run_chaos_soak, run_long_meeting_scenario, run_seed_matrix, NIGHTLY_SEEDS
root = Path("/tmp/reliability-soak")
print(run_seed_matrix(meetings_root=root/"n", seeds=NIGHTLY_SEEDS, hours=0.05, ci_short=True)["ok"])
for s in (1,2,3,5,8,13,21,34):
    assert run_chaos_soak(meetings_root=root/"c", seed=s, hours=3.0, speakers=6)["ok"], s
print(run_long_meeting_scenario(meetings_root=root/"l", hours=4.0)["ok"])
PY
```
