# Ночной QA устойчивости live (2026-12-06)

**Репозиторий:** `ca11mebaraka/jazz-scribe` · **ветка:** `main` · **версия:** 0.1.21 (без bump/тегов)  
**Область:** Node bridge / join-host, ingest, очередь ASR, запись, dual-join selftest, стресс-эмулятор без SaluteJazz.  
**Не трогали:** параметры/модели ASR, глоссарии, protocol-логику, скрипты упаковки.

## Вердикт

Пайплайн стал устойчивее к обрывам ASR, переполнению очереди, плохим WAV, нехватке диска и Windows-путям. Локально: **pytest 351 passed**, **ruff clean**, **bridge 28 passed / 1 skipped**. Стресс без реальной комнаты измерил пик RSS и задержку ingest.

## Что проверено и сделано

| Сценарий | Было | Стало |
|----------|------|--------|
| Переподключение ingest | `connectTcpWithRetry` + event | + RU-подсказка при исчерпании попыток; тест |
| Падение ASR mid-meeting | воркер мог умереть | `asr_error`, очередь жива, следующие сегменты обрабатываются |
| Переполнение / lag (RTF) | безлимитный backlog | soft-cap `max_queued_audio_seconds` (default 300), drop-oldest, `lost_audio_seconds`, RU hint (throttle 5 с) |
| Диск / логи | рост `bridge-*.log` без ротации | `ensure_disk_space`, ротация ~5 МиБ × 3 |
| Ctrl+C / закрытие окна | finish в `finally` | RU-сообщение; тесты finish / idempotent / `bridge_reconnected` |
| Длинные встречи / RAM | load-sim без RSS | `stress-sim` + `load-sim --measure-ram` |
| Несколько спикеров / overlap | load-sim + multi_speaker | + корпуса noise / interruptions / three_speakers |
| Пустые треки / битый WAV / rate | assert в offline | `audio_io` + RU `AudioIoError`; empty PCM skip |
| Windows (кириллица, пробелы, cp1252, AV, права) | частично | тесты путей; RU hints antivirus/admin; `_console` cp1252 |

## Метрики стресс-эмулятора (mock ASR, без SaluteJazz)

Команда:

```bash
jazz-scribe stress-sim --speakers 3 --duration-minutes 2 --chunk-seconds 0.25 \
  --asr mock --max-queued-audio-seconds 45
jazz-scribe load-sim --speakers 4 --rounds 8 --asr mock --async-asr --measure-ram
```

| Прогон | peak RSS | latency | lag / overflow |
|--------|----------|---------|----------------|
| stress-sim 3 spk × ~2 мин proxy | ≈36.5 МиБ | p50≈0.03 мс, p95≈0.05–1.2 мс | max_queue_depth=45; overflow_drop при лимите 45 с (ожидаемо при мгновенном enqueue mock) |
| load-sim 4×8 async | ≈27 МиБ | latency_proxy≈1.2 мс | lost_audio=0; asr_chunks=32 |

Пик RSS на mock не моделирует Whisper/GigaAM; для живой 2–3 ч встречи смотреть `run_meta.json` на реальном профиле.

## Новые / расширенные тесты

- `tests/test_asr_crash_recovery.py`
- `tests/test_asr_queue_overflow.py`
- `tests/test_disk_log_rotation.py`
- `tests/test_audio_io_resilience.py`
- `tests/test_windows_paths_resilience.py`
- `tests/test_live_shutdown.py`
- `tests/test_stress_emulator.py`
- `tests/test_selftest_resilience_corpora.py`
- `tests/test_errors_ru.py`
- `bridge/test/reconnect.test.mjs` (RU hint)

## Корпуса selftest

- `noise_ru` — фоновый шум / помехи  
- `interruptions_ru` — перебивания, короткие паузы  
- `three_speakers_ru` — 3 спикера  
- уже был `fast_speech_ru` — покрыт тестом списка корпусов  

Синхронизированы: `tests/fixtures/selftest/` и `src/jazz_scribe/selftest/fixtures/`.

## Ошибки оператору (RU + подсказка)

Модуль `jazz_scribe.errors_ru` — формат `сообщение` + `→ действие`. Примеры в [troubleshooting-ru.md](../runbook/troubleshooting-ru.md).

## Ограничения ночной смены

- Реальный SaluteJazz dual-join / Chromium на этой VM не гонялся (нет секретов комнаты в задаче; эмулятор закрывает контракт «без реального Jazz»).
- 2–3 часа wall-clock не симулировались целиком: proxy через `stress-sim --duration-minutes` + метрики очереди/RSS.
- Параметры ASR / модели / глоссарии / protocol / packaging не менялись.

## Локальная верификация

```text
ruff check src tests          → All checks passed
pytest -q                     → 351 passed
cd bridge && npm test         → 28 pass, 1 skip
```
