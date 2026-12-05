# Ночной QA устойчивости live (2026-12-06)

**Репозиторий:** `ca11mebaraka/jazz-scribe` · **ветка:** `main` · **версия:** 0.1.21 (без bump/тегов)  
**Область:** Node bridge / join-host, ingest, очередь ASR, запись, dual-join selftest, стресс/long-meeting эмуляторы без SaluteJazz.  
**Не трогали:** параметры/модели ASR, глоссарии, protocol-логику, скрипты упаковки.

## Вердикт

Пайплайн устойчивее к обрывам ASR, переполнению очереди, плохим WAV, диску и Windows-путям.  
**CI на `5f6cebf` зелёный** ([run 47566125774](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47566125774)).  
Ускоренная 150‑мин встреча на **реальном GigaAM CPU** (`v2_ctc`): peak RSS ≈2.0–2.1 ГБ, рост ≈230 МиБ, longform stitch 30 с → 2 чанка ≤20 с без ошибок.  
Атрибуция на корпусах 3–5 спикеров / перебивания: `attribution_accuracy=1.0` (perfect-hyp); `audio_loss_ratio=0` на perfect path.

## Что проверено и сделано

| Сценарий | Было | Стало |
|----------|------|--------|
| Переподключение ingest | `connectTcpWithRetry` + event | + RU-подсказка при отказе; тест |
| Падение ASR mid-meeting | воркер мог умереть | `asr_error`, очередь жива |
| Переполнение / lag (RTF) | безлимитный backlog | soft-cap + drop-oldest + RU hint |
| Диск / логи | рост логов | free-space check + ротация ~5 МиБ × 3 |
| Ctrl+C / закрытие окна | finish в `finally` | RU-сообщение + тесты |
| Длинные встречи / RAM | load-sim | `stress-sim` + **`long-meeting-sim`** + GigaAM CPU |
| GigaAM >25 с | chunk stitch | unit + real: 30 с → `[320000, 160000]` samples |
| 3–5 спикеров / перебивания | multi_speaker (2) | + noise / interruptions / three / **five_speakers** |
| Windows paths / cp1252 / AV | частично | **`--self-check`** probes + RU hints |
| Пустые / битый WAV / rate | assert | `audio_io` + RU `AudioIoError` |

## Метрики: mock stress

```bash
jazz-scribe stress-sim --speakers 3 --duration-minutes 2 --chunk-seconds 0.25 --asr mock
jazz-scribe load-sim --speakers 4 --rounds 8 --asr mock --async-asr --measure-ram
```

| Прогон | peak RSS | latency | lag / overflow |
|--------|----------|---------|----------------|
| stress-sim 3 spk | ≈36.5 МиБ | p50≈0.03 мс | overflow при лимите 45 с (мгновенный enqueue) |
| load-sim 4×8 async | ≈27 МиБ | ≈1.2 мс | lost_audio=0; asr_chunks=32 |

## Метрики: GigaAM long-meeting (ускоренные 150 мин)

```bash
jazz-scribe long-meeting-sim --meeting-minutes 150 --audio-budget-minutes 2 \
  --long-utterance-seconds 30 --asr gigaam --asr-profile fast --sync-asr
```

| Прогон | peak RSS | rss_growth | lag | overflow | asr_chunks | artifacts |
|--------|----------|------------|-----|----------|------------|-----------|
| async + cap 120 с | ≈2075 МиБ | ≈235 МиБ | max_lag≈3.4 с | drop 14 (ожидаемо при burst) | 6 | ~5.7 КиБ |
| **sync** (без overflow) | ≈2064 МиБ | ≈229 МиБ | max_lag≈0.01 с | 0 | 14 | ~8 КиБ |
| direct 30 с stitch | ≈2008 МиБ | — | — | — | **2 чанка** (20 с+10 с) | — |

Тон/тишина → пустой транскрипт (норма для mock-tone); склейка чанков без падения и без превышения longform threshold. Для речи смотреть live/selftest WAV.

## Атрибуция / audio_loss

| Корпус | attribution_accuracy (perfect-hyp) | audio_loss_ratio | notes |
|--------|-------------------------------------|------------------|-------|
| `interruptions_ru` | 1.0 | 0 | pause_ms_after ≤120 |
| `three_speakers_ru` | 1.0 | 0 | |
| `five_speakers_ru` | 1.0 | 0 | 5 спикеров, barge-in |
| swap-names (five) | 0.0 | — | confusion_count = N (детектор ок) |

Причины «ошибок» атрибуции в live обычно: mute/empty capture (`audio_loss_ratio`), неверный display name в hyp, или окно align в scorer — на perfect-hyp путь чистый; корпуса расширены для регрессий.

## Windows `--self-check`

Проверки (POSIX тоже валидирует логику путей):

1. Запись в `meetings/Встреча тест/сессия 1/`  
2. WARN при stdout ≠ UTF-8 без `PYTHONUTF8`  
3. WARN Chromium missing/stub + антивирус hint  
4. FAIL если app home под Program Files  

## Документация

Обновлены: `troubleshooting-ru.md`, `asr-and-bridge.md`, `testing.md`, `architecture/data-flows.md`, `architecture/components.md`.

## Тесты (добавлено во 2-й волне)

- `tests/test_gigaam_longform_chunks.py`
- `tests/test_long_meeting_emulation.py`
- `tests/test_self_check_windows.py`
- `tests/test_attribution_multi_overlap.py`
- (+ волна 1: crash/overflow/disk/wav/shutdown/stress/corpora/errors)

## Ограничения

- Dual-join к реальной комнате SaluteJazz на этой VM не гонялся (секреты комнаты вне scope).
- 2–3 ч wall-clock ускорены через sparse PCM (`--audio-budget-minutes`); span в meta = 150 мин.
- ASR params / models / glossaries / protocol / packaging не менялись (только portable longform buffer copy).

## Локальная верификация (волна 2)

```text
CI 5f6cebf                     → success
ruff check src tests           → All checks passed
pytest (new + related)         → green
GigaAM long-meeting-sim sync   → asr_errors=0, overflow=0, stitch OK
```
