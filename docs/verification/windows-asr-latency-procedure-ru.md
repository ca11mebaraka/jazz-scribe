# Процедура замера ASR latency / RTF на Windows (issue #55)

Цель: воспроизводимые цифры `fast` / `balanced` на reference laptop без внешнего профилировщика.
Агентная VM Linux **не** заменяет эти цифры — заполните таблицу на реальном Windows portable.

**Автоматизированный harness (предпочтительно):**  
[`docs/runbook/asr-latency-windows-ru.md`](../runbook/asr-latency-windows-ru.md) ·  
`scripts/measure-asr-latency-windows.cmd` → `report.json` / `report.md` (schema 1, L1–L5).  
Design: [`docs/design/asr-latency-windows-task33-ru.md`](../design/asr-latency-windows-task33-ru.md).

## Подготовка

1. Portable zip ≥ v0.1.21, распакован вне Program Files.
2. `jazz-scribe.cmd fetch-models --profile balanced` (и `fast`, если отдельно).
3. `jazz-scribe.cmd preflight --asr auto --asr-profile balanced` — диск/RAM/модели OK.
4. Закрыть тяжёлые приложения; питание «высокая производительность»; сон отключён на время прогона.

## Прогон A — synthetic / long-sim (без комнаты)

```bat
jazz-scribe.cmd long-meeting-sim --meeting-minutes 30 --audio-budget-minutes 2 ^
  --asr auto --asr-profile fast --sync-asr --meeting-id win-lat-fast
jazz-scribe.cmd long-meeting-sim --meeting-minutes 30 --audio-budget-minutes 2 ^
  --asr auto --asr-profile balanced --sync-asr --meeting-id win-lat-balanced
```

Считать из `meetings\<id>\run_meta.json`: `median_rtf`, `p50_latency_ms`, `max_latency_ms`, `peak_rss_mb`.

## Прогон B — live mock (bridge без SaluteJazz)

```bat
jazz-scribe.cmd live --mock --asr auto --asr-profile balanced --meeting-id win-live-mock
REM ~60 с речи/тишины, затем Ctrl+C
```

## Прогон C — реальная комната (опционально)

1. Заполнить `.env` (секреты не в отчёт).
2. `jazz-scribe.cmd live --asr auto --asr-profile balanced`
3. 5–10 минут живой речи; Ctrl+C.
4. Снять те же поля `run_meta` + выборочно `latency_ms` из `events.jsonl`.

## Шаблон результатов (заполнить вручную)

| Профиль | median_rtf | p50_latency_ms | max_latency_ms | peak_rss_mb | ПК / ОС | Дата |
|---------|------------|----------------|----------------|-------------|---------|------|
| fast | | | | | | |
| balanced | | | | | | |

Сохраните JSON/копии `run_meta` рядом: `docs/verification/windows-asr-latency-<YYYY-MM-DD>/`.

## Связь с #52

Агрегаты latency/RSS уже пишутся в live `run_meta` (`p50_latency_ms`, `max_latency_ms`, `peak_rss_mb`).
