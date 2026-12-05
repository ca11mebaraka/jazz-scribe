# Spike #72: публикация аудио спикера в комнату SaluteJazz (результат)

Дата: 2026-12-05 (Europe/Moscow).  
Пакеты: `@salutejs/jazz-sdk-web@26.11.23`.  
Связь: [#72](https://github.com/ca11mebaraka/jazz-scribe/issues/72), эпик [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71), дизайн [`selftest-ru.md`](selftest-ru.md).

## Вывод: **да**

Официальный путь **C** работает в headless Chromium: WebAudio `MediaStreamDestination` (тон 440 Hz) → `room.setUserAudioInput(stream)` → `muteAudioInput(false)`. Второй участник («Протоколист (запись)») видит спикера в roster и получает remote PCM с **maxRms > 0** (`addTrack`). Playwright `--use-fake-device-for-media-stream` **не нужен**.

## Факты (live probe)

| Вопрос | Результат |
|--------|-----------|
| `setUserAudioInput` принимает произвольный `MediaStream` | **Да** (не только `getLocalDevices`) |
| Unmute после publish | **Да** — `muteAudioInput(false)`; `isAudioInputMuted === false` |
| Два SDK-сеанса / два Playwright context | **Да** — разные `createSdkToken` (`sub`/`userName`) |
| Remote PCM energy | **Да** — remote maxRms ≈ **0.25** (local ≈ 0.25) |
| Отдельный participant | **Да** — roster «Спикер (самотест)»; track source `addTrack` |
| Комната | `conferences.createRoom` + `leave({ endConference: true })` (как #62) |
| Headless | `ignoreDefaultArgs: ['--mute-audio']`; `--use-fake-ui-for-media-stream`; `autoplay-policy=no-user-gesture-required` |
| Fake-device на протоколисте | **Не использовался** (запрет из `browser_launch.mjs`) |
| Эхо | Протоколист local muted; захват только remote; кросс-context эхо не наблюдалось |
| Качество тона | Local/remote RMS почти равны (~0.248) — заметных потерь амплитуды нет |
| Задержка до первой энергии | ~**2.0 s** после attach capturer (~6 s от `tPlayStart` оркестратора с учётом join) |
| Потери | Remote frames накапливаются; maxRms стабилен; silent regression (#16) не воспроизведён |
| Track `muted: true` | Флаг MediaStreamTrack remote может быть `muted: true` при ненулевом PCM — ориентироваться на RMS, не на `track.muted` |

### Live probe (без секретов)

- Env: `JAZZ_SDK_KEY` present (length only); room URL/id — нет → временная комната.
- Скрипты: `bridge/scripts/selftest_audio_spike_host.mjs`, `bridge/scripts/run_selftest_audio_spike.mjs`.
- Метрики прогона: `speakerLocalMaxRms≈0.248`, `remoteMaxRms≈0.248`, `remoteTracks=1`, `latencyToFirstEnergyMs≈2046`, `rosterSpeakerSeen=true`.

## Рекомендации по #73–#80

| Issue | Что менять в плане |
|-------|--------------------|
| **#73** dual-join | **Go без изменений гипотезы.** Базировать на spike-скриптах: два context, один `createRoom`, mid-run room bridge, имена ролей. Не один `JazzClient` на две роли. |
| **#74** TTS + fixtures | **Go путь C.** Декод WAV/`AudioBufferSource` → тот же `MediaStreamDestination` → `setUserAudioInput`. Fake-file (A) только fallback в отдельном browser-процессе спикера. |
| **#75** offline WER | **Без блокера** от spike. |
| **#76** live orchestrator | **Go.** Speaker host = spike publish API; scribe = существующий `join_host` (mute local). Оркестратор синхронизирует `tPlayStart` с clock Node. |
| **#77** latency/loss | Считать latency от оркестраторного `tPlayStart`/`tPlayEnd`, не только от attach. Loss: remote frames + maxRms>ε; не доверять `track.muted`. Пороги §7.2 ок как черновик. |
| **#78** multi-speaker | Два speaker-context (подтверждено dual-session). |
| **#79** CI + Windows | Live: secrets + `createRoom`; Chromium без `--mute-audio`. Fake-device не включать на scribe. |
| **#80** privacy docs | Имена «Спикер (самотест)» / «Протоколист (запись)» — подтверждены в roster. |

**Epic #71:** фаза 0 **разблокирована**. Вариант C — основной; A — опциональный fallback только для speaker browser process.

## Ограничения

- Chromium `--use-fake-device-for-media-stream` — process-wide; нельзя смешать с «чистым» remote capture в том же процессе → для A нужен отдельный browser у спикера.
- Headless autoplay: нужен `autoplay-policy=no-user-gesture-required` + `AudioContext.resume()`.
- SDK `sdkBot` по-прежнему null — disclosure только именами.
- Spike мерил тон, не речь/ASR WER.

## Out of scope этого spike

Код фич оркестратора/TTS/scorer; UI scrape; internal Jitsi API.
