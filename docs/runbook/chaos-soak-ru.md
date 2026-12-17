# Chaos-soak (ускоренная встреча со сбоями)

Команда: `jazz-scribe chaos-soak --seed N --hours H`  
Только **mock** ASR (без сети и моделей). Одна длинная ускоренная встреча с инъекцией сбоев по фиксированному seed.

## Что инжектируется

| Kind | Смысл |
|------|--------|
| `network_drop` | Пауза PCM + `bridge_reconnected` |
| `asr_hang` | Краткая задержка mock ASR |
| `load_spike` | Всплеск PCM-кадров |
| `overflow` | Урезанный backlog → drop oldest |
| `force_defer` | `live→deferred` с продолжением записи WAV |
| `sigterm_resume` | `finish()` mid-meeting + новый pipeline на той же папке |
| `bad_frame` | Битые IPC-кадры |
| `participant_churn` | leave/join участников |
| `auth_refresh` | Истечение токена / смена пароля → `reauth` + `bridge_reconnected{resumed:true}` без wipe папки |
| `host_close` | Хост закрыл комнату → `meeting_ended` → `finish()` |

Во время прогона пишется `bridge.log` и вызывается `rotate_log_file` (порог маленький в `--ci-short`). В отчёт попадают `artifact_bytes` / `log_rotated` / `rss_growth_mb`.

## Инварианты (после выхода)

1. **lost_audio_logged** — если `overflow_drop_count>0`, в `events.jsonl` есть `asr_queue_overflow` (консоль может троттлиться).
2. **transcript_monotonic** — `ts_start` в `transcript.jsonl` не убывает.
3. **no_duplicate_utterances** — нет *подряд* одинаковых `(participant_id, text)`.
4. **protocol_assembled** — `protocol.md` + валидный `protocol.json` (extractive).
5. **rss_bounded** — peak RSS < 2048 МиБ (mock).
6. **no_hung_asr_workers** — нет живых `asr-worker` потоков после `finish()`.
7. **chaos_injected** — в логе есть хотя бы одно chaos-событие.
8. **artifacts_bounded** — суммарный размер `meetings/<id>/` ≤ 64 МиБ (ускоренный mock).

## Сценарии ночного QA (pytest / helpers)

Mock-only, без SaluteJazz / Chromium. Реализация: `jazz_scribe.chaos_soak` + `tests/test_live_scenarios_night.py`.

| Сценарий | Helper | Что проверяем |
|----------|--------|----------------|
| Токен/пароль mid-meet | `run_auth_refresh_scenario` | transcript до ≤ после; `auth_failed`→`bridge_reconnected`; protocol |
| 3ч ускоренно | `run_long_meeting_scenario(hours=3)` | RSS soft growth <512 МиБ; `artifact_bytes`; ротация `bridge.log` |
| Dual-join / две сессии | `run_dual_session_race` | нет кросс-leak между папками; resume той же папки без wipe; consecutive dedupe |
| Хост закрыл комнату | `run_host_close_scenario` | `meeting_ended`→`recording_state=left`; protocol; нет hung workers |

Отчёт: [`docs/verification/qa-night-live-scenarios-2026-12-06-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/verification/qa-night-live-scenarios-2026-12-06-ru.md).

## Примеры

```bash
# Один сид, 3 часа симуляции (PCM sparse ≈1.5 мин)
jazz-scribe chaos-soak --seed 1 --hours 3

# Матрица из 10 сидов (отчёт)
jazz-scribe chaos-soak --matrix --hours 3

# Nightly CI (коротко)
jazz-scribe chaos-soak --matrix --seeds 1,8,21 --ci-short --hours 0.05
```

Артефакты: `meetings/chaos-soak-s<N>/` (`chaos_report.json`, `chaos_log.json`, `run_meta.json`, `protocol.md`).

Сиды отчёта wave 12: `1 2 3 5 8 13 21 34 55 89`. Nightly: `1 8 21` в `evals-nightly.yml` (не в push CI).
