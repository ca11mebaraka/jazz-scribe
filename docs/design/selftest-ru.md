# Дизайн: модуль самотестирования (спикер + протоколист)

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design** (код фич не входит; реализация — отдельными issues).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Связанные материалы: [`docs/testing.md`](../testing.md), [`docs/privacy.md`](../privacy.md), ADR-0001, [`docs/research/salutejazz-connection.md`](../research/salutejazz-connection.md), [`docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md`](../verification/ru-asr-cpu-benchmark-report-2026-12-05.md), spike чата [#62](https://github.com/ca11mebaraka/jazz-scribe/issues/62) / [`chat-spike-result-ru.md`](chat-spike-result-ru.md).

## 1. Цель

Автоматически проверять end-to-end качество протоколирования **через реальную комнату SaluteJazz**, без ручных говорящих:

1. Бот-**спикер** подключается в комнату, озвучивает эталонный текст (TTS) и публикует аудио в микрофонный трек.
2. Бот-**протоколист** («Протоколист (запись)») подключается вторым участником и гоняет обычный пайплайн (PCM → ASR → transcript).
3. Модуль сверяет эталон и распознанное: WER/CER, нормализация, сопоставление по репликам, задержка, потери аудио, атрибуция спикеров.
4. Результат — отчёт `json` + `md`, пороги pass/fail, запуск локально на Windows без админа и в CI (live — по секретам / schedule; offline-скоринг — в каждом PR).

Язык документов и эталонов — русский. Скрытая запись запрещена: оба участника видны под понятными display name.

## 2. Исследование SaluteJazz Web SDK (аудио + два клиента)

Проверено по `@salutejs/jazz-sdk-web@26.11.23` (типы), публичной документации developers.sber.ru и коду моста (`bridge/browser/join_host.mjs`, `bridge/src/browser_launch.mjs`, spike #62).

| Возможность | Факт | Примечание |
|-------------|------|------------|
| Создание комнаты SDK | **Да** — `client.conferences.createRoom` / `createConference` | Как в spike #62: временная комната + `leave({ endConference: true })` |
| Два участника = два SDK-сеанса | **Да** | Разные `createSdkToken` (`userName` / `sub`) + два Playwright browser/context |
| Публикация микрофона | **Да** — `room.setUserAudioInput(stream: MediaStream \| undefined)` | Официальный путь; отключение — вызов без аргумента |
| Mute/unmute | **Да** — `room.muteAudioInput(boolean)` | Протоколист сейчас мутит вход (`true`); спикеру нужен `false` после `setUserAudioInput` |
| Remote PCM per participant | **Да** — `addTrack` / `getParticipantMediaSource` | Уже используется протокостом |
| Один `MediaStream` → одна комната | Документировано | Не шарить один stream между двумя комнатами/ролями |
| Headless PCM | Работает при `ignoreDefaultArgs: ['--mute-audio']` | Иначе `maxRms=0` (#16 / #20) |
| `--use-fake-device-for-media-stream` | **Не включать** на протоколисте | Явно запрещено в `browser_launch.mjs`: мешает remote WebRTC |
| Fake UI permissions | Уже есть `--use-fake-ui-for-media-stream` | Достаточно для getUserMedia-проб SDK |
| Синтетический mic без устройства | **Web Audio `MediaStreamDestination`** | Smoke уже есть в `pcm_capture_smoke.test.mjs` |
| SDK bot flag | По-прежнему `null` (#18/#54) | Disclosure только через имена |
| Эхо / AEC | Риск при публикации + захвате в одном контексте | Развести роли по контекстам; протоколист не публикует; спикер не захватывает remote для ASR |

**Вывод:** штатный путь самотеста — два headless Chromium-контекста, комната через `createRoom`, спикер публикует `MediaStream` через `setUserAudioInput`, протоколист слушает remote track обычным мостом. Playwright fake-device — только как **опциональный** запасной провайдер на стороне спикера, не как default.

## 3. Варианты подачи аудио спикера

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. Chromium `--use-file-for-fake-audio-capture` | Файл WAV как «микрофон» | Простая подача файла | Конфликтует с remote capture; нужен отдельный browser; слабый контроль таймингов реплик |
| B. Virtual cable / OS loopback | VB-Cable и аналоги | Реалистичный mic | Требует админ/драйвер → **ломает Windows no-admin** |
| **C. WebAudio `AudioBufferSource` → `MediaStreamDestination` → `setUserAudioInput` (рекомендация)** | TTS/WAV в браузере спикера | Без админа; контроль пауз; совместимо с SDK; уже proven локально | Нужен spike live: SDK принимает ли произвольный MediaStream (не только `getLocalDevices`) |
| D. Только room-simulator / fixtures | Без SaluteJazz | Дешёвый CI | Не ловит SDK/WebRTC/атрибуцию remote id |

**Рекомендация: C как основной путь; A — fallback только в browser спикера; D остаётся слоем offline-скоринга.** Spike фазы 0 обязан подтвердить C на live `createRoom`.

## 4. Архитектура

```mermaid
flowchart TB
  subgraph orchestrator [Selftest Orchestrator]
    Corp[Корпус эталонов]
    TTS[TTS provider local-first]
    Score[Scorer WER/CER/latency]
    Report[report.json + report.md]
  end

  subgraph room [SaluteJazz room via createRoom]
    Spk[Спикер: display name «Спикер самотеста»]
    Scr[Протоколист: «Протоколист запись»]
  end

  Corp --> TTS
  TTS -->|WAV/PCM| Spk
  Spk -->|setUserAudioInput MediaStream| room
  Scr -->|addTrack remote PCM| Bridge[Jazz Bridge]
  Bridge -->|IPC pcm_frame + events| Pipe[Python pipeline ASR]
  Pipe --> Transcript[transcript.jsonl]
  Corp --> Score
  Transcript --> Score
  Score --> Report
```

### 4.1. Компоненты

1. **Orchestrator (Python CLI)** — создаёт/получает room id+password (через Node helper), поднимает два браузерных сеанса, проигрывает сценарий корпуса, ждёт финальный transcript, считает метрики, пишет отчёт, выставляет exit code.
2. **Speaker host (browser page)** — SDK join с именем спикера; загрузка/декод аудио; `MediaStreamDestination`; `setUserAudioInput` + unmute; маркеры времени реплик (`t0`, `t_end`) в лог оркестратора.
3. **Scribe host** — существующий `join_host` / `sdk_session` без публикации mic (mute local); захват только remote.
4. **Scorer** — нормализация текста, alignment реплик, WER/CER, latency, loss, speaker attribution; пороги из конфига.
5. **Corpus** — версионируемые эталоны без ПДн в `tests/fixtures/selftest/` (короткие тексты + опционально предгенерированные WAV).

### 4.2. Два экземпляра SDK

| | Спикер | Протоколист |
|--|--------|-------------|
| Playwright | Отдельный `browser` **или** отдельный `context` | Отдельный |
| `createSdkToken.userName` | `Спикер (самотест)` | `Протоколист (запись)` |
| `sub` / iss | Уникальные (`jazz-scribe-selftest-speaker` / `…-scribe`) | Уникальные |
| `setUserAudioInput` | Да | Нет (mute) |
| PCM capture | Нет (или только diagnostics) | Да, remote speaker id |
| Секреты | Только env (`JAZZ_SDK_KEY`) | То же |

Один процесс Node может держать два Playwright page; **не** один `JazzClient` на две роли (разные identity/token). Комната: один раз `createRoom`, оба `join` с одним `roomId`/`password`.

### 4.3. Эхо и crosstalk

- Протоколист не публикует audio/video.
- Спикер не подписывает remote tracks в ASR.
- Не использовать общий `AudioContext` между страницами.
- При двух спикерах в будущем — два speaker-контекста или последовательные реплики с разными `participant_id` (предпочтительно два speaker-сеанса).
- Метрика crosstalk: энергия на «чужом» track во время чужой реплики (порог RMS).

## 5. TTS (локально first)

Провайдеры (абстракция `TtsProvider`):

| Provider | Приоритет | Заметки |
|----------|-----------|---------|
| `piper` / `espeak-ng` / Windows SAPI | **default local** | Portable binaries в user profile; без admin |
| Предгенерированные WAV в fixtures | CI-friendly | Нет runtime TTS |
| Облачный TTS (SaluteSpeech и др.) | **opt-in** | Только `selftest.tts.allow_cloud: true` + ключ из env; по умолчанию выкл |

Требования: 16 kHz mono PCM/WAV на выходе (или ресемпл в оркестраторе); русский голос; стабильные тайминги для latency.

## 6. Метрики и нормализация

### 6.1. Нормализация текста (до WER/CER)

Единая функция для эталона и гипотезы:

- Unicode NFC, lower-case (ru);
- ё → е (конфиг);
- удаление пунктуации / лишних пробелов;
- нормализация чисел (опционально, v2);
- trim.

### 6.2. Сопоставление реплик

1. **Порядок + speaker id** (основной): эталонные utterances с `speaker_role` / ожидаемым display name → гипотезы из `transcript.jsonl` с тем же remote `participant_id`.
2. Alignment: greedy / DTW по нормализованным строкам при пропусках ASR.
3. Агрегаты: micro-WER по всем токенам; per-utterance WER; CER на символах.

Библиотека: `jiwer` (или чистая Levenshtein) — только в test/selftest extra, не в runtime продукта.

### 6.3. Задержка

- `t_play_start` / `t_play_end` — со стороны спикера (оркестратор clock).
- `t_asr_first` / `t_asr_final` — из transcript / pipeline timestamps.
- Метрики: `latency_to_first_token_ms`, `latency_to_final_ms`, p50/p95 по репликам.
- Связь с #52 / #55 (utterance latency в `run_meta.json`).

### 6.4. Потери аудио

- Спикер: длительность отправленного PCM / RMS > ε.
- Протоколист: `pcm_stats` frames, `maxRms`, `lost_seconds` / gaps в seq (если есть).
- Fail при `maxRms≈0` на remote speaker track после unmute (регресс #16).

### 6.5. Несколько спикеров и атрибуция

- Эталон помечает `speaker_id` / display name.
- Pass: каждая реплика в transcript с корректным `participant_id`/`participant_name`.
- Метрики: `attribution_accuracy`, `speaker_confusion_count`.
- v1: 1 спикер + протоколист; v1.1: 2 спикера (два speaker-контекста).

## 7. Корпус и пороги

### 7.1. Корпус

`tests/fixtures/selftest/` (без ПДн, короткие клипы):

| Набор | Содержание | Назначение |
|-------|------------|------------|
| `smoke_ru` | 3–6 коротких фраз | Быстрый live/CI smoke |
| `meeting_ru` | Реплики «решение / поручение / срок» | Ближе к протоколу |
| `multi_speaker_ru` | Чередование двух имён | Атрибуция |

Каждый item: `id`, `text`, `speaker`, опционально `audio_wav`, `pause_ms_after`.

### 7.2. Пороги pass/fail (черновик, уточнить после spike)

| Метрика | smoke | meeting |
|---------|-------|---------|
| WER | ≤ 0.35 | ≤ 0.25 (профиль quality) |
| CER | ≤ 0.20 | ≤ 0.15 |
| attribution_accuracy | ≥ 0.95 | ≥ 0.98 |
| remote maxRms | > 0 | > 0 |
| latency_to_final_ms p95 | inform (не fail v1) | inform → порог после #55 |
| audio_loss_ratio | ≤ 0.05 | ≤ 0.02 |

Пороги — в `config/selftest.yaml` (или секция `selftest` общего конфига); CI может ужесточать/ослаблять через env.

## 8. Отчёты

Каталог прогона: `meetings/selftest-<ts>/` или `docs/verification/selftest-<date>/` для сохранённых приёмочных.

**`selftest-report.json`** (минимум):

```json
{
  "schema": 1,
  "started_at": "...",
  "ended_at": "...",
  "room_created": true,
  "participants": ["Спикер (самотест)", "Протоколист (запись)"],
  "corpus": "smoke_ru",
  "asr_profile": "quality",
  "tts_provider": "espeak-ng",
  "metrics": {
    "wer": 0.0,
    "cer": 0.0,
    "attribution_accuracy": 1.0,
    "latency_to_final_ms": {"p50": 0, "p95": 0},
    "audio_loss_ratio": 0.0,
    "remote_max_rms": 0.0
  },
  "utterances": [],
  "pass": true,
  "failed_checks": []
}
```

**`selftest-report.md`** — человекочитаемая сводка без секретов (нет ключей, паролей, полных room URL с `psw`).

Exit code оркестратора: `0` = pass, `1` = fail порогов, `2` = infra/SDK error.

## 9. CI и Windows без админа

| Режим | Где | Что нужно |
|-------|-----|-----------|
| Offline scorer + fixtures | Каждый PR | Без `JAZZ_SDK_KEY`; unit + alignment |
| Browser smoke MediaStreamDestination | PR при наличии Chromium | Уже паттерн skip-if-no-browser |
| Live selftest | `workflow_dispatch` / schedule | Secrets: `JAZZ_SDK_KEY`; room через `createRoom` (не UI-room заказчика) |
| Local Windows | Portable zip / venv user profile | TTS local или WAV fixtures; без admin; Playwright/Chromium portable |

Live CI **не** должен требовать постоянную UI-комнату заказчика: создавать временную через SDK (как #62), завершать конференцию в `finally`.

Секреты только env / Cursor Secrets / GitHub Actions secrets. В логи — длина ключа / boolean presence, не значение.

## 10. Приватность и disclosure

- Имена: **«Спикер (самотест)»** и **«Протоколист (запись)»** — оба видны в roster.
- Комната самотеста — техническая; не записывать чужие встречи.
- Артефакты только локально / CI artifacts с ретеншеном; не коммитить сырой PCM длинных прогонов.
- Облачный TTS/ASR — только opt-in (продуктовый ASR остаётся локальным CPU).
- Обновить [`docs/privacy.md`](../privacy.md) секцией «Самотестирование» в отдельном issue.

## 11. Этапы реализации

| Фаза | Issue-тип | Содержание | DoD |
|------|-----------|------------|-----|
| **0** | spike | Публикация синтетики/WAV в комнату через `setUserAudioInput`; второй участник видит non-zero remote PCM | Отчёт go/no-go в `docs/verification/` или `docs/design/` |
| **1** | feature | Dual-join harness: createRoom, два контекста, имена, leave/end | Два participant в roster; артефакты без секретов |
| **2** | feature | TTS provider local-first + WAV fixtures | Абстракция + espeak/piper/SAPI или fixtures |
| **3** | feature | Нормализация + WER/CER + utterance align (offline) | Unit-тесты на корпусе |
| **4** | feature | Оркестратор live: спикер играет корпус → протоколист ASR → scorer | CLI + report json/md + exit code |
| **5** | feature | Latency + audio loss метрики | Поля в отчёте; связь run_meta |
| **6** | feature | Multi-speaker attribution (2 спикера) | Метрика attribution_accuracy |
| **7** | feature | Пороги + CI workflow (offline always; live manual) | Документация запуска Windows |
| **8** | docs | privacy / testing / runbook selftest | Согласовано с disclosure |

Порядок жёсткий для 0→1→4; 2 и 3 можно параллелить после 0; 5–6 после 4; 7–8 в конце.

## 12. Риски

| Риск | Влияние | Митигация |
|------|---------|-----------|
| `setUserAudioInput` отвергает stream не из `getLocalDevices` | Блокер фазы 0 | Spike; fallback fake-file только в speaker browser; при no-go — эскалация |
| Headless autoplay / AudioContext suspended | Нет звука | `autoplay-policy=no-user-gesture-required` + `ctx.resume()` |
| Эхо / протоколист слышит себя | Мусор ASR | Mute local; не публиковать на scribe |
| Fake-device ломает remote PCM | Регресс #16 | Не включать на scribe launch |
| Тариф Studio / лимиты createRoom | Live CI flaky | Schedule редко; backoff; кэш room на сессию |
| Качество TTS искажает WER | Ложные fail | Предгенерированные WAV эталона + отдельная метрика TTS-free |
| Параллельный агент правит `docs/backlog.md` | Конфликт merge | `git pull --rebase` перед правкой |
| Секреты в отчётах | Утечка | Чеклист маскирования; review |

## 13. Out of scope

- Код фич в PR дизайна (допускаются только минимальные probe-скрипты в spike-issue).
- Electron UX, Authenticode.
- Облачный ASR как основной путь.
- Диаризация одного mixed track (у нас per-track SDK).
- UI scrape / DIY WebRTC (ADR-0001).

## 14. Связь с текущим бэклогом

- Заменяет/конкретизирует строку Ready «RU WER / multi-speaker live with 2 remote ids».
- Пересекается с #52/#55 (latency), #56 (AudioWorklet — не блокер v1 ScriptProcessor), #59 (ASR lag — selftest должен ловить).
- Эпик чата #61 — ортогонален; возможный конфликт только в `docs/backlog.md`.

## 15. Issues

| Фаза | Issue |
|------|-------|
| Epic | [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) |
| 0 spike publish audio | [#72](https://github.com/ca11mebaraka/jazz-scribe/issues/72) |
| 1 dual-join | [#73](https://github.com/ca11mebaraka/jazz-scribe/issues/73) |
| 2 TTS + fixtures | [#74](https://github.com/ca11mebaraka/jazz-scribe/issues/74) |
| 3 offline WER/CER | [#75](https://github.com/ca11mebaraka/jazz-scribe/issues/75) |
| 4 live orchestrator | [#76](https://github.com/ca11mebaraka/jazz-scribe/issues/76) |
| 5 latency / loss | [#77](https://github.com/ca11mebaraka/jazz-scribe/issues/77) |
| 6 multi-speaker | [#78](https://github.com/ca11mebaraka/jazz-scribe/issues/78) |
| 7 CI + Windows | [#79](https://github.com/ca11mebaraka/jazz-scribe/issues/79) |
| 8 privacy docs | [#80](https://github.com/ca11mebaraka/jazz-scribe/issues/80) |
| Этот дизайн-док | [#81](https://github.com/ca11mebaraka/jazz-scribe/issues/81) |

## 16. Критерии готовности дизайна

- [x] Архитектура двух ролей и путь SDK описаны
- [x] Этапы 0–8 и риски зафиксированы
- [x] Epic + step issues открыты в GitHub (#71–#81)
- [x] `docs/backlog.md` обновлён
