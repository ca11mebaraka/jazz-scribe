# Профиль слабой машины — GigaAM CPU RTF (2026-12-06)

**Хост:** 4 vCPU, ~15 ГиБ RAM, Linux, torch 2.5.1 CPU, `gigaam` 0.1.0, веса `~/.cache/gigaam`.  
**Клип:** `src/jazz_scribe/selftest/fixtures/audio/meeting_ru/m2.wav` (≈6.05 с).  
**Метод:** `taskset -c …` + `OMP_NUM_THREADS` + `torch.set_num_threads`; скрипт `scripts/measure_gigaam_cpu_rtf.py`.  
**Сырые JSON:** [`weak-machine-2026-12-06/`](weak-machine-2026-12-06/).  
**Runbook:** [`docs/runbook/weak-machine-ru.md`](../runbook/weak-machine-ru.md).

## Вердикт

1. GigaAM `v2_rnnt` на этом хосте даёт RTF **0.05–0.13** (1–4 потока) — запас до preflight WARN **0.7**.
2. RSS после load ≈ **1.82–1.85 ГиБ** — согласуется с preflight `need=2200` МиБ.
3. При **RTF≈1** и **3 спикерах** (mock sleep) live-очередь стабильно уходит в **overflow → deferred** и пересекает **lag≥8 с**; запись не рвётся, catch-up на finish.
4. Дефолт: GigaAM теперь выставляет `cpu_threads` = физ. ядра (`JAZZ_ASR_CPU_THREADS` override) + pin OpenMP/torch. Preflight добавил check `cpu` и усилил hints RTF/RAM.

## Таблица RTF

| Model | threads (taskset) | median RTF | RSS MiB |
|-------|-------------------|------------|---------|
| v2_rnnt | 1 | 0.133 | 1822 |
| v2_rnnt | 2 | 0.082 | 1824 |
| v2_rnnt | 4 | 0.053 | 1852 |
| v2_ctc | 2 | 0.073 | 1812 |

Эффективная нагрузка N говорящих на одном worker ≈ **RTF×N** (грубо). Для RTF=0.13 и 3 спикеров ≈0.4 — ещё ниже 0.7; на 2c ноутбуке с фоном Chromium запас меньше.

## Очередь (mock RTF, 3 speakers)

| target RTF | median_rtf | max_lag_s | overflow_drops | mode |
|------------|------------|-----------|----------------|------|
| 0.9 | 0.902 | 6.6 | 1 | deferred |
| 1.0 | 1.002 | 8.2 | 1 | deferred |
| 1.2 | 1.202 | 8.8 | 1 | deferred |

Подтверждены пороги: downgrade/lag alert с **8 с**, overflow drop-oldest, auto-defer.

## Изменения в коде (малые)

- `GigaAMEngine`: `cpu_threads` + `_apply_cpu_thread_cap` / `JAZZ_ASR_CPU_THREADS`
- `preflight`: check `cpu`; hints → weak-machine runbook
- docs: `docs/runbook/weak-machine-ru.md`

## Воспроизведение

```bash
PYTHONPATH=src python3 scripts/measure_gigaam_cpu_rtf.py --threads 1,2,4 \
  --out /tmp/gigaam-rtf.json
```
