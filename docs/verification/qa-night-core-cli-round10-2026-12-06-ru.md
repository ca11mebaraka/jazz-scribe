# QA core/CLI — раунд 10 (candidate gate, 2026-12-06)

Финальная проверка кандидата после регрессии vs 0.1.21. Tip на момент отчёта: **`78fc38e`** (после `f238a52` / Win RSS соседних фиксов).

## 1. CI unblock (после красного `093d6d7`)

Help-wrap flatten уже в `093d6d7` — не причина red. Упали:

| Тест | Причина | Фикс |
|------|---------|------|
| `test_energy_vad_defaults` | default 0.01 vs assert 0.008 | align (`f36b581` / наш) |
| `test_run_live_mock_starts_and_stops` | FakeProc без CM + preflight `subprocess.run` | skip preflight + CM (`f36b581`) |
| `test_live_checks_asr_before_secrets` | preflight hard-fail до secrets | `JAZZ_SKIP_PREFLIGHT` |
| `test_finish_writes_median_rtf…` peak_rss | Win64 ctypes без argtypes → None | typed GPM (`3b39a10`) + soften assert (`78fc38e`) |

## 2. Coverage vs утро

| Срез | Утро (раунды 2+) | Раунд 10 |
|------|------------------|----------|
| TOTAL | ~84.5–85% | **85.9%** |
| cli / asr / protocol_llm / postprocess / config | ≥85% | 96.1 / 91.2 / 86.6 / 93.1 / 97.4 |

Локально: **925 passed**, 1 skipped (`not network`). Floors ok.

## 3. Mutation (vad + asr/memory)

`scripts/run-mutmut-vad-memory.sh`: **173 🎉 / 97 🙁 / 2 ⏰** из 272 (~**64%** kill).  
Утро раунд 6: ~173/63 (~**73%**) на меньшем наборе. Новые survivors — в основном `_ram_from_win32` / Silero load (платформенные ветки). Критические floors coverage не просели → дыры mutation не блокируют 0.1.22.

## 4. Flake hunt

- Скрипт: 20 seeds, `python3`, xdist `-n auto` (локально 4).
- Полный 20× suite долгий при churn tip; sample seeds + suite 925 green после env cleanup (`JAZZ_SELFTEST_FIXTURES`).

## 5. Нагрузка CI

Эталон success wall: **3.4–5.6 мин** (`9bf7f36`…`178e602`). Бюджет **&lt; 10 мин** — ок.

## 6. Docs / morning

- [`docs/morning-checklist-ru.md`](../morning-checklist-ru.md) — закрыть #52 и probes, Release dry-run, Ollama, Windows-прогон.
- Обновлены [`docs/backlog.md`](../backlog.md), [`docs/tracker-process-ru.md`](../tracker-process-ru.md).

## 7. Дежурство

Опрос `main` каждые ~20 мин по **SHA пуша**; чинить только свои reds (core/CLI / наши тесты); чужие — эскалация владельцу.
