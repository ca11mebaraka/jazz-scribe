# Профиль слабой машины (CPU live)

Минимальные требования и настройки потоков для `live` с GigaAM на CPU + Chromium bridge.  
Измерения: [`docs/verification/qa-weak-machine-gigaam-2026-12-06-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/verification/qa-weak-machine-gigaam-2026-12-06-ru.md).

## Минимум

| Ресурс | Минимум | Комфортно | Комментарий |
|--------|---------|-----------|-------------|
| Физ. ядра CPU | **2** | **4** | 1 ядро — не для live ASR; bridge/Chromium конкурирует |
| Свободная RAM | **~4 ГиБ** | **≥6 ГиБ** | GigaAM RSS ≈1.8–2.0 ГиБ (preflight need 2200 МиБ + запас) |
| Диск под WAV | **~115 МиБ/ч × треки** | +protocol/logs | 16 кГц mono PCM16; `preflight --hours N` |
| Сеть | DNS/TLS SaluteJazz | — | без секретов в логах |

`preflight` check id: `cpu`, `ram`, `disk`/`hours_wav`, `asr_probe` (WARN если RTF>**0.7**).

## Потоки ASR (GigaAM / Whisper)

| Переменная / API | Смысл |
|------------------|--------|
| `JAZZ_ASR_CPU_THREADS=N` | Жёсткий потолок (1/2/4…) до загрузки модели |
| default | `physical_cpu_count()` (не SMT) + `torch.set_num_threads` / `OMP_NUM_THREADS` |
| Whisper | `cpu_threads` в faster-whisper тот же принцип |

Замер GigaAM `v2_rnnt` на 4 vCPU (taskset + OMP), клип `meeting_ru/m2.wav` ≈6 с:

| Потоки | median RTF | RSS после load |
|--------|------------|----------------|
| 1 | **0.13** | ≈1.82 ГиБ |
| 2 | **0.08** | ≈1.82 ГиБ |
| 4 | **0.05** | ≈1.85 ГиБ |
| `v2_ctc` @2 | **0.07** | ≈1.81 ГиБ |

Все значения ≪ порога preflight **0.7** и target `fast` **0.35** на этом хосте. На ноутбуке 2c с фоном RTF растёт — смотрите `asr_probe`.

Повтор:

```bash
taskset -c 0-1 PYTHONPATH=src OMP_NUM_THREADS=2 \
  python3 scripts/measure_gigaam_cpu_rtf.py --threads 2 --model v2_rnnt
```

## Очередь live при RTF ≈ 1 (3 участника)

Один ASR-worker; при RTF сегмента ≈1 и 3 параллельных дорожках backlog растёт.

Симуляция mock sleep=`audio_s×RTF` (3 speakers):

| target RTF | median_rtf | max_queue_lag | overflow | asr_mode |
|------------|------------|---------------|----------|----------|
| 0.9 | 0.90 | ≈6.6 с | ≥1 | **deferred** |
| 1.0 | 1.00 | ≈8.2 с | ≥1 | **deferred** |
| 1.2 | 1.20 | ≈8.8 с | ≥1 | **deferred** |

Пороги (код, без изменений смысла):

1. **lag ≥ 8 с** → `suggest_profile_downgrade` (quality→balanced→fast); alert `asr_queue_lag`.
2. **lag ≥ 20 с** → принудительно `fast`.
3. **queue overflow** (`max_queued_audio_seconds`, default live ~45 с / soak test 8 с) → drop-oldest + часто `live→deferred`.
4. Preflight **RTF > 0.7** → WARN (запас до RTF≈1 под нагрузкой спикеров).

WAV/recording при deferred **продолжается**; catch-up на `finish()`.

## Рекомендации оператору

1. Перед встречей: `jazz-scribe preflight` (смотрите `cpu` / `ram` / `asr_probe`).
2. Слабый CPU (2 ядра): `--asr-profile fast` (GigaAM `v2_ctc`), `JAZZ_ASR_CPU_THREADS=1` или `2`, закройте лишние вкладки.
3. 3+ активных говорящих и `asr_probe` RTF >0.5: держите `JAZZ_AUTO_DEFER_ASR=1` (default on в актуальных сборках) — лучше deferred, чем silent drop без догона.
4. Мало RAM: `--asr-low-memory` / Whisper `small`; GigaAM всё равно хочет ~2 ГиБ.
5. Диск: `meetings purge --older-than-days …`; ориентир **115 МиБ/ч × число PCM-треков**.

## Связанные доки

- [`user-guide-ru.md`](user-guide-ru.md) — профили ASR  
- [`troubleshooting-ru.md`](troubleshooting-ru.md) — preflight ids  
- [`asr-and-bridge.md`](asr-and-bridge.md) — движки  
- [`chaos-soak-ru.md`](chaos-soak-ru.md) — инъекции overflow/defer  
