# ASR + SaluteJazz bridge

## ASR ([ADR-0007](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/adr/0007-gigaam-ru-auto.md); ADR-0002 superseded)

| Engine | Install | When |
|--------|---------|------|
| `mock` | (built-in) | CI / offline |
| `gigaam` | `pip install "jazz-scribe[asr-gigaam]"` (in portable zip v0.1.21+) | Explicit RU engine (`v2_rnnt` / `v2_ctc`) |
| `faster_whisper` | `pip install "jazz-scribe[asr-whisper]"` | Multilingual / EN / GigaAM fallback |
| `auto` | (default for `live` and live selftest) | **RU** → GigaAM if installed, else Whisper; **non-RU** → Whisper first |

Profiles: `--asr-profile fast|balanced|quality` (см. `jazz_scribe.asr.profiles`; при лаге очереди — `suggest_profile_downgrade`). VAD: `--vad energy` (default) or `silero` (`JAZZ_SILERO=1` enables hub model).

Default profile mapping (SOVA real-speech):

- GigaAM: `fast` → `v2_ctc`; `balanced`/`quality` → `v2_rnnt` (~449 MiB download, ~2 GB RSS). Live auto-switch **перезагружает** веса (`GigaAMEngine.set_profile`); в PyPI `gigaam==0.1.0` нет beam/temperature — рычаг профиля только id модели v2 (не v3/v4).
- Whisper: `fast` → `small`; **`balanced` → `medium`** (better SOVA WER than turbo, less RAM); `quality` → `large-v3-turbo` (~5 GB RAM). Auto-switch тоже перезагружает веса.
- RAM shortfall or `--asr-low-memory` → Whisper `turbo→medium` / `medium→small`
- Explicit override: `--asr-model v2_rnnt|medium|small|large-v3-turbo|…`
- Live selftest report shows **resolved** engine/model (e.g. `gigaam/v2_rnnt`), not a forced Whisper label

Decode safety defaults (Whisper path):

- `language=ru`
- `initial_prompt` with meeting context + glossary terms
- **Post-ASR polish (default ON):** number/date phrases → digits; term glossary (`Salute Jazz`→`СалютДжаз`, …). Raw ASR kept as `raw_text` in `transcript.jsonl`. Disable: `--no-asr-polish`. Custom map: `--asr-glossary-file config/asr_glossary.toml`.
- `condition_on_previous_text=False`
- turbo: stricter `no_speech_threshold` / `compression_ratio_threshold`, higher `min_speech_ms`, `min_chunk_s`, Silero `vad_parameters`
- post-filter: expanded subtitle blocklist + repetition detector (turbo short chunks)

```bat
python -m jazz_scribe simulate --asr mock
python -m jazz_scribe serve-ingest --asr auto --asr-profile balanced --asr-language ru --asr-glossary "СалютДжаз" --asr-glossary "протоколист" --port 8765
python -m jazz_scribe serve-ingest --asr faster_whisper --asr-profile balanced --asr-low-memory
```

Models download into cache / `models/` (gitignored). Portable zip ships Python deps (Whisper + GigaAM/CPU torch) but **not** weights; first RU run downloads GigaAM ~449 MiB. Never commit weights.

## Bridge

See [`bridge/README.md`](../../bridge/README.md).

1. `python -m jazz_scribe serve-ingest --meeting-id live1 --asr mock`
2. `cd bridge && npm install && npm run mock -- --port 8765`
3. Live: set Secrets (`JAZZ_SDK_KEY`, `JAZZ_ROOM_ID`, `JAZZ_ROOM_PASSWORD`) then `node src/index.mjs --port 8765`

`--status-only` prints env **presence** (and `JAZZ_SDK_KEY` length only).

## Live resilience / QA без комнаты

```bat
python -m jazz_scribe self-check
python -m jazz_scribe stress-sim --speakers 3 --duration-minutes 2 --asr mock
python -m jazz_scribe long-meeting-sim --meeting-minutes 150 --audio-budget-minutes 8 --asr gigaam --asr-profile fast --sync-asr
python -m jazz_scribe long-meeting-sim --meeting-id same --resume --asr mock
python -m jazz_scribe contention-sim --speakers 4 --rounds 8 --cpu-contention-threads 8 --asr faster_whisper --asr-model medium
python -m jazz_scribe contention-sim --mixed-language --asr language_router --cpu-contention-threads 8
python -m jazz_scribe resilience-load --speakers 32 --asr mock --sync-asr
```

- `self-check`: кириллица/пробелы в путях, cp1252, Chromium/антивирус, права записи (без admin).
- `long-meeting-sim`: ускоренные 2–3 ч (sparse PCM) + utterance >25 s для GigaAM stitch; метрики **VmRSS** / `rss_plateau_delta_mb` / lag / артефакты в `run_meta.json`. `--resume` дописывает ту же папку.
- `contention-sim`: 4 трека + N busy CPU threads (прокси Chromium/LLM); `--mixed-language` → RU/EN router.
- `resilience-load`: 30+ участников, churn, silence→speech, noise, network flap.
- При переполнении очереди смотрите RU-подсказку и `lost_audio_seconds`; снизьте профиль или нагрузку.
- Bridge crash / Ctrl+C / SIGTERM: `finish()` + protocol из частичного транскрипта; mid-session ingest reconnect с exponential backoff.
- Live alerts: `JAZZ_ALERT_LAG_SECONDS` / `JAZZ_ALERT_OVERFLOW_DROPS` / `JAZZ_ALERT_RSS_MB` / `JAZZ_ALERT_RSS_GROWTH_MB`.
- ASR hang watchdog: `JAZZ_ASR_TIMEOUT_SECONDS` (default 120) → `asr_timeout`, сегмент пропускается, запись жива.
- CPU overload fallback: alerts → `asr_mode=deferred` (`JAZZ_AUTO_DEFER_ASR=1`); PCM пишется в `meetings/<id>/deferred_pcm/`; расшифровка на `finish()`.
- Mock bridge races: `node src/index.mjs --mock` + scenarios в `bridge/src/mock_session.mjs` (`leave_before_join` / `double_leave` / `same_name_join`).
- Bridge CI: `npm run lint` + `npm run test:coverage` (c8).
- Live glossary: `--glossary-file` / `--asr-glossary-file` + `--participants` / `--participants-file`; roster join mid-meeting расширяет polish без рестарта ASR.
- Long-sim regression gates: overflow/lost/lag/plateau/`asr_mode=live` (см. `tests/test_wave6_resilience.py`).
- Selftest live (Windows): default `--asr auto` → GigaAM если установлен; отчёт пишет `asr_engine` (`engine/model`), `app_version`, 5 utterance rows для `smoke_ru`.
- Audio path (waves 7–8): bridge ресемплит capture → 16 кГц; Python `prepare_pcm_for_asr` / `GatedAsrEngine` — mono + 16 кГц + soft-normalize. Live-лог: `sample_rate_mismatch`, если кадр ≠16000 (типично 48 кГц WebRTC). Кривая WER vs packet loss: `jazz_scribe.audio_path.packet_loss_wer_curve`. Регрессии: `tests/test_wave8_sample_rate.py`.
- PCM capturer (#56): join host предпочитает **AudioWorklet** (`pcm-capture`, ring 4096 @ ctx rate → resample на main → `pcm_s16le@16000`). Env `JAZZ_PCM_CAPTURER`:
  - `auto` (default) — worklet, при недоступности/ошибке → ScriptProcessor + warning;
  - `worklet` — только worklet, иначе hard-fail сессии;
  - `scriptprocessor` — принудительный откат на deprecated SP.
  Протокол IPC (`type:pcm` / `pcm_frame`) не меняется. Selftest spike/dual_join использует тот же `pcm_worklet_core`.
- Record-only: `--asr none` пишет `meetings/<id>/deferred_pcm/` и `recordings/<participant>.wav` без live ASR; после SIGKILL — `recover_wav_header(path)`.
- Concurrent meetings: разные `--meeting-id` / порты; общий пул весов `jazz_scribe.asr.pool` (GigaAM/Whisper); mock/`none` не шарятся.
- Secrets: пароли/токены не в логах/argv/crash (`scrubSecretText` / `scan_artifacts_for_secrets`); meetings dir `0700` (POSIX).
- Overload (wave 9): при лаге/overflow — `asr_mode=deferred` (`JAZZ_AUTO_DEFER_ASR=1`); 4+ параллельных встреч с async ASR + `protocol` (`provider=none`) после `finish()`. Регрессии: `tests/test_wave9_overload.py`.
- Preflight (wave 10): `jazz-scribe preflight [--url …]` — Node/bridge, диск→часы WAV, RAM, модели, DNS/TLS без секретов, env password present, meetings perms, Windows сон, ASR RTF probe (warn >0.7). `live` печатает облегчённый preflight (только WARN/FAIL); `JAZZ_SKIP_PREFLIGHT=1` отключает.

Отчёт ночного QA: [`../verification/qa-night-live-2026-12-06-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/verification/qa-night-live-2026-12-06-ru.md).

## Live room

Секреты комнаты — только Cursor Secrets / локальный `.env` (не чат). Live join verified; чек-лист: [`live-join-verification.md`](live-join-verification.md). Сбои: [`troubleshooting-ru.md`](troubleshooting-ru.md).
