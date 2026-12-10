# Verification: RSS components + run_meta schema 2 (задача #29 / issue #52)

Дата: 2026-12-10 (Europe/Moscow).  
Ветка: `cursor/rss-measure-task29-0f78`.  
Design: [`docs/design/rss-profile-windows-task29-ru.md`](../design/rss-profile-windows-task29-ru.md).

## Этап 1 — замерочный скрипт

```bash
PYTHONPATH=src python3 scripts/measure_rss_components.py --queue-seconds 120 --load-asr none
PYTHONPATH=src python3 -m pytest tests/test_measure_rss_components.py -q
```

Прогон Cloud Agent (Linux `cursor`, 6.12.115+, Python 3.12.3, ~16 GiB RAM):

| Компонент | RSS (MiB) | Статус |
|-----------|----------:|--------|
| python_self | 17.2 | измерено на агенте |
| queue_buffer (120 s mono) | 11.0 | измерено (≈ ожидаемых 10.99) |
| asr_model GigaAM/Whisper | — | **требует прогона на машине владельца** |
| node_bridge / chromium | — | **требует live на Windows владельца** |

Windows PowerShell 5.1 в агенте: **нет**.

## Этап 2 — schema 2 / tree RSS

Тесты (локально на агенте):

```bash
PYTHONPATH=src python3 -m pytest \
  tests/test_rss_tree_schema2.py \
  tests/test_run_meta_asr_metrics.py \
  tests/test_measure_rss_components.py \
  tests/test_runtime_memory_caps.py -q
```

Ожидание: все зелёные. Windows-CI после push PR.

Ключевые гарантии тестов:

- старые `run_meta` без `metrics_schema_version` читаются;
- `peak_rss_mb` остаётся self;
- `JAZZ_RSS_TREE=0` отключает bridge peak;
- p95 nearest-rank;
- live `--max-queued-audio-seconds` / env resolver.

## Требует прогона на машине владельца

См. список в Project Context `internal/rss-measure-task29-ru.md`.
