# Ночные сценарии live/bridge (2026-12-06)

**Область:** mock-only устойчивость (без SaluteJazz / dual Chromium).  
**Код:** `src/jazz_scribe/chaos_soak.py` · тесты `tests/test_live_scenarios_night.py`  
**Runbook:** [`docs/runbook/chaos-soak-ru.md`](../runbook/chaos-soak-ru.md)

## Вердикт

Четыре операторских сценария покрыты helpers + pytest на mock ASR. Инъекции `auth_refresh` / `host_close` добавлены в общий `CHAOS_KINDS`. Реальный dual Chromium не требуется для этой проверки.

## Результаты

| # | Сценарий | Результат | Ключевые проверки |
|---|----------|-----------|-------------------|
| 1 | Истечение токена / смена пароля mid-meet | **PASS** | `transcript_preserved`; события `auth_failed`→`reauth`→`bridge_reconnected{resumed:true}`; protocol |
| 2 | 3ч mock-встреча (ускоренное время) | **PASS** | `rss_bounded` + soft growth; `artifacts_bounded` (≤64 МиБ); `log_rotated` (`bridge.log`→`.1`) |
| 3 | Dual-join / две сессии | **PASS** | нет кросс-leak `dual-a`↔`dual-b`; shared resume без wipe; consecutive dedupe |
| 4 | Хост закрыл комнату | **PASS** | `meeting_ended`→`recording_state=left`; protocol; `no_hung_asr_workers` |

Локальный прогон:

```bash
PYTHONPATH=src python3 -m pytest tests/test_live_scenarios_night.py tests/test_chaos_soak_wave12.py -q
# 11 passed
```

## Как воспроизвести

```bash
PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
from jazz_scribe.chaos_soak import (
    run_auth_refresh_scenario,
    run_long_meeting_scenario,
    run_dual_session_race,
    run_host_close_scenario,
)
root = Path('/tmp/live-scenarios')
print(run_auth_refresh_scenario(meetings_root=root)['ok'])
print(run_long_meeting_scenario(meetings_root=root, hours=3)['ok'])
print(run_dual_session_race(meetings_root=root)['ok'])
print(run_host_close_scenario(meetings_root=root)['ok'])
PY
```

Артефакты: `meetings/<scenario>/scenario_report.json` (+ `chaos_report.json` для long-meeting).

## Замечания

- Dual-join здесь — **две mock-сессии / resume одной папки**, не Playwright path C.
- Ротация логов в soak использует заниженный `max_bytes` (512–2048), чтобы сработать на коротком CI.
- Protocol golden / ASR decode-параметры не менялись.
