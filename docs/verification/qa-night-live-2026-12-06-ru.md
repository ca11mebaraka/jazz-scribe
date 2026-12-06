# Ночной QA устойчивости live (2026-12-06)

**Репозиторий:** `ca11mebaraka/jazz-scribe` · **ветка:** `main` · **версия:** 0.1.21 (без bump/тегов)  
**Область:** Node bridge / join-host, ingest, очередь ASR, запись, dual-join selftest, стресс/long-meeting эмуляторы без SaluteJazz.  
**Не трогали:** параметры/модели ASR, глоссарии, protocol-логику, скрипты упаковки.

## Вердикт

Пайплайн устойчивее к обрывам ASR, переполнению очереди, плохим WAV, диску и Windows-путям.  
**CI на `946eb07` (наследник wave2 `5aa84d5`) зелёный** ([run 47568188638](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47568188638)); CI на самом `5aa84d5` был cancelled следующим push.  
**Волна 3:** рост RSS ~229 МиБ оказался в основном артефактом `ru_maxrss` (HWM). После caps + `release_asr_caches` + замера **VmRSS**: GigaAM growth ≈26 МиБ, `rss_plateau_delta_mb` ≈0…−13 (plateau). Whisper medium: growth ≈0. Сбои bridge/resume/meta/disk/Ctrl+C + protocol из partial — покрыты тестами.  
**Волна 4:** mid-session ingest reconnect (`runSessionWithReconnect`), track-ended re-attach, 30+ resilience-load, `/scribe` rate-limit + injection sanitize, SIGTERM→finish/protocol, live alerts (lag/overflow/RSS) с порогами и тестами.  
**Волна 5:** mock-SFU races (leave-before-join / double leave / same-name); Node c8 coverage+lint+process guards; ASR/LLM watchdogs; auto deferred ASR (`live→deferred` по `live_alerts`, catch-up на `finish`); `word_attribution_accuracy` на overlap/interruptions.  
**Волна 6:** long-sim 150 м после GigaAM overlap + watchdog/deferred; E2E deferred stitch без дыр/дублей; live `--glossary-file`/`--participants` + dynamic roster→polish; selftest live auto/GigaAM + 5 utterance mock + engine/model/version в отчёте.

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

| Прогон | peak RSS | rss_growth | plateau Δ | lag | overflow | asr_chunks |
|--------|----------|------------|-----------|-----|----------|------------|
| wave2 sync (`ru_maxrss`) | ≈2064 МиБ | ≈229 МиБ | — | ≈0.01 с | 0 | 14 |
| **wave3 VmRSS + caps** budget 2 мин | ≈1801 МиБ | **≈26 МиБ** | **≈+2 МиБ** | ≈0.08 с | 0 | 14 |
| wave3 VmRSS budget 6 мин | ≈1820 МиБ | ≈26 МиБ | **≈−13 МиБ** | ≈0.09 с | 0 | 38 |
| direct 30 с stitch | ≈2008 МиБ | — | — | — | — | **2 чанка** |

Источник «роста 229 МиБ»: HWM `ru_maxrss` + безлимитный `_rtf_samples` / chat-id set + torch scratch без trim. Фикс: VmRSS, deque(512), trim chat ids, `release_asr_caches` + `malloc_trim` каждые N чанков, стрим lines без удержания всего PCM.

Тон/тишина → пустой транскрипт (норма для mock-tone); склейка чанков без падения. Для речи — live/selftest WAV.

## Метрики: Whisper medium + contention / RU+EN

```bash
jazz-scribe long-meeting-sim --asr faster_whisper --asr-model medium --sync-asr \
  --meeting-minutes 150 --audio-budget-minutes 2
jazz-scribe contention-sim --speakers 4 --rounds 8 --cpu-contention-threads 8 \
  --asr faster_whisper --asr-model medium
jazz-scribe contention-sim --mixed-language --asr language_router \
  --cpu-contention-threads 8 --speakers 4 --rounds 6
```

| Прогон | peak/before | growth | median_rtf | max_queue_lag | overflow | notes |
|--------|-------------|--------|------------|---------------|----------|-------|
| Whisper medium long-sim | peak≈2276 / workset≈1280 | **0** | 0.003 | ≈0.08 с | 0 | plateau Δ≈−1 МиБ |
| medium + 4 трека + **8 CPU** | ≈1617 | ≈0 | **0.12** | **≈125 с** | 0 | очередь догоняет; depth=32 |
| RU+EN router + 8 CPU | ≈2497 (оба движка) | **0** | **≈15** | **≈216 с** | 0 | map `p0/p1:ru,p2/p3:en` |

Под конкуренцией Chromium/LLM (8 busy threads) RTF/lag растут ожидаемо; soft-cap очереди + drop-oldest остаются страховкой.

## Сбои и продолжение встречи

| Сценарий | Результат |
|----------|-----------|
| Bridge crash mid-meeting | RU `bridge_crashed`; `finish()` + protocol; transcript сохранён |
| Resume той же папки | `--resume` / тот же `--meeting-id` — append, без wipe |
| Обрезанный `run_meta.json` | `_meta_recovered` + атомарная перезапись метрик |
| ENOSPC на WAV (GigaAM) | `asr_error`, пайплайн жив |
| Ctrl+C | transcript + protocol из partial |
| Protocol после crash | `protocol.md` из частичной расшифровки (provider=none) |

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

Обновлены: `troubleshooting-ru.md`, `asr-and-bridge.md`, `testing.md`, `architecture/data-flows.md`, `architecture/components.md`, этот отчёт (волны 1–3).

## Волна 4: сеть / нагрузка /scribe / SIGTERM / алерты

| Область | Сделано |
|---------|---------|
| Mid-session reconnect | `runSessionWithReconnect` + exponential backoff; `bridge_reconnected` с `resumed` |
| Track loss | `audio_track_ended` → release capturer + requeue; leave очищает capturers |
| Transcript stitch | consecutive (pid,text) dedupe после double-fire |
| 30+ load | `resilience-load` CLI: churn, silence→speech, loud/quiet, noise, flap |
| Hallucination | VAD silence gate + `clean_asr_text` на `[музыка]` / thanks for watching |
| `/scribe` | rate_limit_per_minute, parallel-safe; sanitize name/text (XSS/prompt) |
| Shutdown | SIGTERM/SIGINT → finish + protocol; resume append |
| Monitoring | `live_alerts` + live-log warn; пороги `JAZZ_ALERT_*`; тест порогов |

```bash
jazz-scribe resilience-load --speakers 32 --asr mock --sync-asr
```

## Тесты

**Волна 2–3:** longform / long-meeting / self-check / attribution / memory caps / failure-resume / language router.

**Волна 4:** `tests/test_wave4_resilience.py`, `bridge/test/reconnect.test.mjs` (+ mid-session).

**Волна 5:** `tests/test_wave5_resilience.py`; `bridge/test/mock_session_races.test.mjs` / `ipc_resilience.test.mjs` / `process_guards.test.mjs`; `npm run lint` + `npm run test:coverage` (c8 thresholds).

## Волна 5: mock races / Node / watchdogs / deferred ASR / attribution

| Область | Сделано |
|---------|---------|
| Mock SFU cycle | join→PCM→chat→leave; scenarios `leave_before_join`, `double_leave`, `same_name_join` |
| Node bridge | c8 coverage floors, `scripts/lint.mjs` (`node --check`), bad IPC (empty/broken/huge/unknown), `process_guards` |
| ASR watchdog | `JAZZ_ASR_TIMEOUT_SECONDS` (default 120); `asr_timeout` event; запись жива |
| LLM hang | provider timeout → extractive fallback (уже было); тест деградации |
| Deferred ASR | critical/overload alerts → `asr_mode=deferred`; PCM→`deferred_pcm/*.wav`; catch-up на `finish` |
| Attribution | `word_attribution_accuracy` (доля верно атрибутированных слов); цели: ≥0.95 balanced, ≥0.90 на interruptions; рычаги: window/VAD/silence_ms/speaker_map |

```bash
# Env
JAZZ_ASR_TIMEOUT_SECONDS=120
JAZZ_AUTO_DEFER_ASR=1          # 0 = только ручной enter_deferred_asr
JAZZ_ALERT_LAG_SECONDS=8
```

Рычаги атрибуции при overlap / быстрой смене спикеров: `--window-seconds`, `--vad energy|silero`, `VadUtteranceSegmenter.silence_ms`, corpus `interruptions_ru` / `three_speakers_ru` / `five_speakers_ru`.

## Ограничения

- Dual-join к реальной комнате SaluteJazz на этой VM не гонялся (секреты комнаты вне scope).
- 2–3 ч wall-clock ускорены через sparse PCM (`--audio-budget-minutes`); span в meta = 150 мин.
- ASR decode-параметры / глоссарии / protocol-логика / packaging не менялись; добавлены caps памяти, router orchestration, failure UX, reconnect loop, alerts.
- Language router для live выбирает движок по `participant→language` map (симулятор); автодетект языка аудио не добавлялся.
- Полные 30 мин тишины wall-clock не гонялись (маркер `silence_minutes` + короткий silent frame); `--silence-minutes 30` доступен.

## Локальная верификация (волна 4)

```text
ruff check                     → All checks passed
pytest                         → 635 passed, 2 skipped
bridge npm test                → 29 pass / 1 skip
resilience-load 32 speakers    → rejoin_total≥1, asr_errors=0
alerts thresholds              → lag/overflow/rss fire
```

## Локальная верификация (волна 5)

```text
ruff check (wave5 files)       → All checks passed
pytest tests/test_wave5_resilience.py → 11 passed
bridge npm test                → 39 pass / 1 skip
bridge npm run test:coverage   → stmts/lines ≥85% (floor 60)
bridge npm run lint            → ok
```

## Волна 6: long-sim / deferred stitch / glossary / live selftest

| Область | Сделано |
|---------|---------|
| Long-sim 150 м | mock: overflow=0, lost=0, lag≪30 с, plateau Δ<64 МиБ, asr_mode=live; метрики `asr_timeouts`/`asr_mode` в run_meta |
| SOVA WER gate | baseline `gigaam_v2_rnnt_particle_polish` <0.12; particle polish ≤ pre-particle; SOVA-like polish subset |
| Deferred E2E | live→deferred→finish: catch-up без consecutive dupes, уникальные фразы |
| Glossary/participants | `live` принимает `--glossary-file`/`--participants`; mid-meeting join обновляет polish без `asr_error` |
| Selftest live | CLI `auto` (mock→auto); report `asr_engine=gigaam/v2_rnnt`, `app_version`, 5 aligned utterances |

```bash
jazz-scribe long-meeting-sim --meeting-minutes 150 --audio-budget-minutes 2 \
  --long-utterance-seconds 30 --asr mock --asr-profile fast
jazz-scribe live --glossary-file path.json --participants "Иван Петров" --mock
jazz-scribe selftest --mode live --asr auto   # Windows portable: GigaAM when installed
```

## Локальная верификация (волна 6)

```text
pytest tests/test_wave6_resilience.py + selftest live → 18 passed
long-meeting-sim 150m mock (budget 2m) → overflow=0 lag≈0.4s plateauΔ≈−4
```

## Волна 7: аудио-тракт / security / concurrent / record-only

| Область | Сделано |
|---------|---------|
| Аудио-тракт | Anti-alias 48k→16k (`audio_path.resample_pcm16` + bridge `resampleFloat32`); soft-limit вместо hard-clip; peak-normalize перед VAD; VAD RMS 0.008; GatedAsr всегда приводит к 16 кГц |
| WER vs loss | Кривая packet-loss 0/2/5/10 % на SOVA-like subset через degrade→16k live-path (`packet_loss_wer_curve`); монотонный рост WER |
| Bridge security | `scrubSecretText` / `scrubArgv` в process guards; сканер артефактов `scan_artifacts_for_secrets`; sanitize title/`..`; `restrict_dir` на meetings root |
| Concurrent | `concurrent_meetings` + shared ASR pool; изоляция каталогов/портов; race + crash_cleanup |
| Record-only | `--asr none` → `asr_mode=record`, `deferred_pcm/` + streaming `recordings/*.wav`; `recover_wav_header` после SIGKILL |

Корневая потеря качества: Chromium часто отдаёт 48 кГц несмотря на `AudioContext({16000})`, а ASR ждал 16 кГц без ресемпла → «ускоренная» речь и обвал WER. Фикс на bridge (до IPC) и в `GatedAsrEngine`.

```bash
python -m pytest tests/test_wave7_resilience.py
# record-only, затем офлайн decode:
jazz-scribe serve-ingest --meeting-id rec1 --asr none
# после встречи: protocol / отдельный decode pass по meetings/rec1/recordings/
```

## Локальная верификация (волна 7)

```text
ruff check (wave7)             → All checks passed
pytest tests/test_wave7_*.py   → 15 passed
bridge npm test                → 43 pass / 1 skip
```

## Волна 8: закрепление 48 кГц / границы / нагруз vs offline

### Где реально приходит 48 кГц

| Путь | Источник rate | До фикса | После (waves 7–8) |
|------|---------------|----------|-------------------|
| SaluteJazz WebRTC/Opus → `join_host.capturePcm` | `AudioContext` часто **48000** hardware, несмотря на request 16000 | IPC/`sample_rate` = ctx rate или «как есть» → ASR 16 кГц | `resampleFloat32` → IPC **16000**; stats: `ctxSampleRate` + `rateMismatch` |
| Selftest audio-spike | Tone/playlist явно **48000**; capturer ctx request 16000 | WAV/stats могли уехать на ctx rate | Тот же prepare на Python; bridge join_host path |
| Симулятор | default 16000; `unusual_rate_frames` вводит **48000** | Принимался как accepted, без ресемпла в ASR | `prepare_pcm_for_asr` / gate → 16 кГц; live warn `sample_rate_mismatch` |
| Mock bridge | default **16000** | OK | OK |

### Метрики (CI proxy)

- SOVA-like packet-loss curve: live-path prepare не хуже offline более чем на 0.05 WER.
- Naive «48k bytes as 16k» даёт duration ~3× wall-clock — зафиксировано регрессией.
- Deferred under load: `deferred_pcm/*.wav` пишутся уже на 16 кГц.

```text
pytest tests/test_wave8_sample_rate.py → 22 passed
```

## Волна 9: deferred/overload + 4 ASR + сверка docs

| Область | Сделано |
|---------|---------|
| Overload→deferred | Slow mock + async queue/lag → `asr_mode=deferred`, PCM в `deferred_pcm/`, catch-up на `finish()`, запись не рвётся |
| 4+ ASR workers | 4 concurrent `MeetingSession` с `async_asr` (4 потока), изоляция портов/каталогов, protocol.md на каждую |
| Resilience + protocol | `resilience-load` → deferred pass → extractive `protocol` (`provider=none`) |
| Docs sync | Runbook/testing/CHANGELOG + этот отчёт: волны 7–9, Important 48 кГц |

```text
pytest tests/test_wave9_overload.py → 4 passed
```

## Волна 10: preflight перед live

| Область | Сделано |
|---------|---------|
| CLI | `jazz-scribe preflight [--url] [--json] [--no-network] [--no-asr-probe] [--hours] + ASR flags` |
| Проверки | Node/bridge, диск→часы mono WAV 16 кГц, meetings 0700, RAM, models, env SDK/room/password (без значений), SaluteJazz DNS+TLS, Windows сон, ASR probe RTF |
| Live | облегчённый preflight → только WARN/FAIL; `JAZZ_SKIP_PREFLIGHT=1` |
| Docs | user-guide, portable-windows, troubleshooting, cli-reference, runbook |

```text
SHA main: c26218a (feat preflight + help sync for --asr none)
pytest tests/test_preflight_wave10.py → 7 passed
jazz-scribe preflight --asr mock --no-network → PASS (+ WARN env если нет комнаты)
```

## Волна 11: backlog + bridge coverage + live re-verify

| Пункт | Сделано |
|-------|---------|
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | `peak_rss_mb` + `p50_latency_ms`/`max_latency_ms` в live/`long-sim`/`resilience` `run_meta`; тесты; user-guide |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | Процедура замера Windows (без полевых цифр): `docs/verification/windows-asr-latency-procedure-ru.md` |
| UX | `--asr none` → «только запись WAV…»; docs |
| Bridge c8 | `display_name_rename.mjs` 67%→**99.5%**; все src ≥70% (exclude index/sdk_session) |

Крупное / не трогали (рекомендация): #53 GigaChat Windows field; #54 SDK bot flag (вендор); #56 AudioWorklet (инвазивно); jargon promote; Electron/Authenticode.

### Re-verify (после волн 6–10), mock/ускоренно

| Прогон | Результат |
|--------|-----------|
| selftest offline smoke_ru `--perfect-hyp` | pass, WER=0 |
| selftest live smoke_ru (dual-join, ASR→GigaAM auto) | **pass**, WER=**0.031**, CER≈0.005, wall≈85 с, failed=[] |
| long-meeting-sim 30 м / budget 1 м / mock sync | overflow=0, lost=0, lag≈0.06 с, asr_errors=0, plateauΔ≈**2.4** МиБ, p50_latency≈147 мс |
| resilience-load 32 speakers mock | rejoin_total=9, overflow=0, lost=0, asr_errors=0, lag≈0.8 с |

Регрессий относительно волн 6–10 по этим воротам нет (WER live ~3% на fixture; long-sim/resilience стабильны). Protocol golden CI — зона воркера протокола (не дублировали).

## Волна 12: chaos-soak

| Область | Сделано |
|---------|---------|
| CLI | `jazz-scribe chaos-soak --seed N --hours H [--matrix] [--ci-short]` (mock only) |
| Инъекции | network_drop, asr_hang, load_spike, overflow, force_defer, sigterm_resume, bad_frame, participant_churn |
| Инварианты | lost logged, transcript monotonic, no consecutive dupes, protocol assembled, RSS bound, no hung workers |
| Bugfix | overflow → **всегда** `asr_queue_overflow` в events (консоль по-прежнему throttle) |
| Nightly | seeds `1,8,21` `--ci-short` в `evals-nightly.yml` (не push CI) |
| Docs | [`docs/runbook/chaos-soak-ru.md`](../runbook/chaos-soak-ru.md) |

### Матрица 10 сидов (`--hours 3`, ускоренно)

| seed | ok | overflow_drops | lost_s | asr_chunks | elapsed_s |
|------|----|----------------|--------|------------|-----------|
| 1 | ✓ | 1 | 0.5 | 265 | ≈6.0 |
| 2 | ✓ | 0 | 0 | 289 | ≈5.3 |
| 3 | ✓ | 0 | 0 | 196 | ≈4.7 |
| 5 | ✓ | 0 | 0 | 231 | ≈4.9 |
| 8 | ✓ | 1 | 0.5 | 293 | ≈5.5 |
| 13 | ✓ | 1 | 0.5 | 293 | ≈6.0 |
| 21 | ✓ | 0 | 0 | 293 | ≈5.7 |
| 34 | ✓ | 1 | 0.5 | 228 | ≈5.2 |
| 55 | ✓ | 0 | 0 | 252 | ≈4.8 |
| 89 | ✓ | 1 | 0.5 | 287 | ≈5.1 |

Все 10 сидов: **pass** (инварианты зелёные).

## Итог ночи (live/resilience, волны 1–12)

- Аудио: 48 кГц WebRTC без ресемпла = WER cliff → bridge+Python 16 кГц, warn `sample_rate_mismatch`.
- Security: scrub секретов, scanner артефактов, meetings `0700`.
- Concurrent meetings + shared ASR pool; record-only WAV recover.
- Deferred/overload под нагрузкой; 4 параллельных ASR + protocol.
- Preflight перед встречей + RTF probe.
- Backlog #52 закрыт по коду/docs; bridge coverage; live path re-verify.
- Chaos-soak 10 seeds + overflow log fix; nightly short seeds.
- Отчёты: этот файл; worker notes в Project store `internal/qa-night-wave{5-12}-*.md`.

---

## Дежурство live/bridge (~00:50–07:00 Europe/Moscow)

**Режим:** тик каждые 30 мин; чинить красное только в bridge/live/chaos-soak/preflight; protocol/golden — чужая зона.  
**Tip на закрытии:** `00c2afc` (docs CI poll поверх `ddceda5` pause-snap). CI tip: Lint✓ pwsh✓ Test py3.11/12/13✓ Package✓.

### Починки в нашей зоне

| SHA | Что |
|-----|-----|
| `3b39a10` | Win `peak_rss_mb`: typed `GetProcessMemoryInfo` / K32 |
| `3946f65` | `p50_latency_ms` при нулевой mock latency |
| `c258ad0` / `dcf94fb` | 4 mock-сценария + docs (см. ниже) |
| `2ea2e44` / `c9a316a` | GigaAM `JAZZ_ASR_CPU_THREADS` + preflight `cpu` + weak-machine |
| `28e1e9d` | troubleshooting: ingest peer-RST без stderr Traceback (`13fc88a`) |

Исторические w10 `b41bbaf` / w11 `5a76e64` / w12 `9cd57cf` остались Test✗ на своих SHA (superseded tip’ом). Protocol red mid-night (`e331acb`) — не трогали; закрыто чужим `13fc88a`.

### Chaos-soak дежурства (mock `--ci-short`, 13 сидов/батч)

| Батч | Сиды | Результат |
|------|------|-----------|
| 1–15 | см. лог; непрерывные диапазоны + ранние sparse | **15×13 = 195 прогонов, 0 FAIL** |

Последние батчи: `140–152` … `192–204` — все **13/13 PASS**, новых нарушений инвариантов нет. Ожидаемые chaos-пути: overflow → deferred, lag≥8, RSS soft warn.

### Доп. сценарии (mock-only, Approach A)

Отчёт: [`qa-night-live-scenarios-2026-12-06-ru.md`](qa-night-live-scenarios-2026-12-06-ru.md). Runbook: [`chaos-soak-ru.md`](../runbook/chaos-soak-ru.md).

1. `auth_refresh` — token/password mid-meet + reconnect, `transcript_preserved`.
2. Ускоренные ~3 ч — `artifacts_bounded` ≤64 МиБ, `log_rotated`, `rss_growth_soft`.
3. Dual-session — нет cross-meeting leak; resume folder — без consecutive double-record.
4. `host_close` — `meeting_ended` → finish/protocol, ASR workers released.

`tests/test_live_scenarios_night.py` — зелёный локально весь период.

### Профиль слабой машины

Отчёт: [`qa-weak-machine-gigaam-2026-12-06-ru.md`](qa-weak-machine-gigaam-2026-12-06-ru.md). Runbook: [`weak-machine-ru.md`](../runbook/weak-machine-ru.md).

| Потоки | median RTF (`v2_rnnt`) | RSS |
|--------|------------------------|-----|
| 1 | 0.13 | ≈1.82 ГиБ |
| 2 | 0.08 | ≈1.82 ГиБ |
| 4 | 0.05 | ≈1.85 ГиБ |

Очередь при RTF≈1 и 3 спикерах → lag≥8 + overflow → `live→deferred` (пороги подтверждены). Preflight: check `cpu` (≥2 физ. ядра warn/fail). Чужой pause-snap longform (`ce5af71` / ADR-0015) сохранён; наш thread-cap не сломан.

### Чужие live-adjacent за ночь

- `13fc88a` ingest peer-disconnect logging (Windows RST).
- `ce5af71` GigaAM pause-snap 20 с / 0.5 overlap / ±1 с — troubleshooting обновлён автором.

### Вердикт дежурства

Live/bridge зона стабильна: chaos **195/195**, сценарии и weak-machine задокументированы, tip CI зелёный. Новых больших волн не начинали. Таймер `live-bridge-duty-30m` снят в 07:00 MSK.
