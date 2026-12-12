# Design: AudioWorklet вместо ScriptProcessor в join host (#31 / #38, issue #56)

Дата: 2026-12-11 (Europe/Moscow).  
Статус: **design only** (продуктовый код не входит).  
Трекер: бизнес #31 / повтор #38; issue [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56).  
База: `main` @ `9a60687` (v0.1.33).  
Baseline разработчика: store `internal/audioworklet-task31-ru.md` — **сверено с main, соответствует** (см. §0).  
Не в scope: macOS feature-ветки; bump версии / `CHANGELOG.md` / `docs/release-notes/`; merge PR агентом.

Копия для разработчика (обязательный путь):  
`/cursor/stores/bc-d14fbe22-65b3-4004-9019-49c9785ae4c9/internal/audioworklet-design-task31-ru.md`

## 0. Сверка baseline с main (проверено чтением)

| Утверждение baseline | Факт на `9a60687` |
|----------------------|-------------------|
| Боевой захват только `capturePcm()` в `bridge/browser/join_host.mjs` | OK, `createScriptProcessor(4096, 1, 1)` на стр. ~72 |
| bufferSize 4096, mono, `AudioContext({ sampleRate: 16000 })`, hw часто 48 kHz | OK |
| `resampleFloat32` → `floatToPcm16` → b64 → `onPcm` → `jazzScribeSend({type:"pcm",…,pcm_b64})` | OK |
| Node: `sdk_session` binding → `encodePcmFrame` → TCP `pcm_frame` | OK |
| Зеркало ScriptProcessor в `selftest_audio_spike_host.mjs` (+ esm) / dual_join | OK |
| Unit-тестов на capturer abstraction нет; есть `pcm_math`, `pcm_capture_smoke` (свой SP) | OK |
| Локальный HTTP отдаёт `/join_host.bundle.js`; Playwright `bypassCSP: true` | OK (`sdk_session.mjs`) |

Вендорный ScriptProcessor внутри `@salutejs/jazz-sdk-web` **не трогать**.

## 1. Цель и границы

**Цель:** заменить deprecated `ScriptProcessorNode` на `AudioWorklet` в production capturer (`capturePcm`) для стабильности и меньшего риска глитчей, сохранив wire-формат PCM к Python.

**Acceptance (#56):** worklet в join host bundle; feature detect / fallback задокументирован; live PCM non-silent regression; CI package smoke зелёный.

**Не менять:** IPC v1 (`type:pcm` / `pcm_frame` / `pcm_s16le` @ 16000), Python ingest/pipeline/ASR, fingerprint-алгоритм path-size-v1.

## 2. AudioWorkletProcessor + загрузка модуля

### 2.1. Архитектура capturer (после миграции)

```
MediaStream (remote)
  → HTMLAudioElement (volume 0, как сейчас)
  → AudioContext
  → MediaStreamSource
  → AudioWorkletNode("pcm-capture")   [или ScriptProcessor при fallback]
  → Gain(0) → destination
  → main thread: resample (если нужно) + floatToPcm16 + b64 + jazzScribeSend
```

**Рекомендация по месту resample:** оставить `resampleFloat32` / `floatToPcm16` / b64 на **main thread** (уже есть `pcm_math.mjs`, покрыт unit-тестами). Worklet только копирует float32 channel-0 в transferable/ring и шлёт `port.postMessage`. Альтернатива (resample в worklet) — больше кода в изоляте, сложнее unit без браузера; не v1.

### 2.2. Как отдать код worklet в Chromium

Контекст загрузки страницы (факт): `startBundleServer` в `sdk_session.mjs` — `http://127.0.0.1:<port>/` + ESM `/join_host.bundle.js`, Playwright **`bypassCSP: true`**.

| Вариант | Плюсы | Минусы | Вердикт v1 |
|---------|-------|--------|------------|
| **A. Blob / `URL.createObjectURL`** из строки исходника, вшитой в bundle | Один артефакт `join_host.bundle.js`; не нужен второй URL на сервере; logic/full без новых файлов | Нужен `revokeObjectURL` при release; source map worklet слабее | **Рекомендуется** |
| **B. Отдельный файл** `/pcm_capture_worklet.js` с того же origin | Прозрачный debug; `addModule(origin+path)` | Правка `startBundleServer` + упаковка файла; два артефакта синхронизировать | Запасной |
| **C. data: URL** | Без сервера | Ограничения длины/CSP в будущих политиках; хуже поддержка | Не брать |
| **D. `file://` worklet** | — | Не работает с текущим http origin страницы | Нет |

**Процедура load (вариант A):**

1. Константа `PCM_CAPTURE_WORKLET_SOURCE` (текст класса `extends AudioWorkletProcessor`).  
2. При первом capturer: `blob = new Blob([source], { type: "application/javascript" })`, `url = URL.createObjectURL(blob)`, `await ctx.audioWorklet.addModule(url)`.  
3. Кэш Promise `addModule` на процесс страницы (не грузить модуль на каждого участника).  
4. `new AudioWorkletNode(ctx, "pcm-capture", { numberOfInputs:1, numberOfOutputs:1, outputChannelCount:[1], processorOptions:{…} })`.  
5. На `releaseCapturer` / unload страницы — `revokeObjectURL` если счётчик capturer=0.

**CSP:** сейчас `bypassCSP: true` — Blob и same-origin OK. Если когда-то снимут bypass: оставить Blob **или** same-origin file; не полагаться на `unsafe-eval`. В note реализации: при добавлении CSP header на bundle server — `script-src 'self' blob:`.

### 2.3. Упаковка portable / full / logic и fingerprint

| Путь | Входит в logic-zip? | Влияет на path-size-v1? |
|------|---------------------|-------------------------|
| `bridge/browser/join_host.bundle.js` (после `npm run build:browser`) | Да (`bridge/` в `_ALLOWED_PREFIXES`) | **Нет** — fingerprint только `runtime/python` + `runtime/node` |
| Отдельный `bridge/browser/pcm_capture_worklet.js` (если B) | Да | Нет |
| `runtime/browser/` (Chromium) | Нет (protected) | Нет (не в RUNTIME_ROOTS) |

**Вывод:** смена capturer в bundle **не** ломает runtime fingerprint / logic gate O4. Меняется только content/hash logic-eligible файлов bridge — ожидаемо для logic-канала. Full-zip пересобирает bundle как сейчас (`build:browser` в package pipeline).

Не класть worklet под `runtime/node` / `runtime/python` — иначе path-size-v1.

Selftest spike: либо общий модуль capturer, либо дублировать load-path A в `selftest_audio_spike_host.mjs` (как сейчас дублируется SP).

## 3. Непрерывность PCM

### 3.1. Размер кадра и ring/transfer

| Параметр | ScriptProcessor (сейчас) | AudioWorklet (цель) |
|----------|--------------------------|---------------------|
| Quantum / callback | 4096 samples/channel | Обычно **128** frames/quantum (рендер quantum Chromium) |
| IPC нагрузка если слать каждый quantum | — | Слишком часто (~375 Hz @48k) |
| Рекомендация v1 | — | **Накопительное кольцо** в worklet: буфер до **4096** samples @ `ctx.sampleRate`, затем `port.postMessage({ samples: Float32Array }, [transfer])` |

Так сохраняется ~тот же размер/частота кадров, что у SP (≈256 ms @16k / ≈85 ms @48k до resample).

Transfer: `Float32Array` buffer через transferable; main thread не копирует лишний раз до resample.

Альтернатива (emit каждый quantum + coalesce на main) — допустима, но ring в worklet проще для gap-метрик на границе process().

### 3.2. Щели при подключении и старте

Риски:

1. **Latency `addModule`** до первого `process` — поток WebRTC уже идёт, PCM ещё не шлётся.  
2. Пересоздание capturer на `track_ended` / re-attach (`pendingRemoteIds`).  
3. `AudioContext` `suspended` до `resume`.

Митигации (норматив):

- `addModule` один раз на страницу **до** или при первом `attachAudio` (не на каждый pid).  
- Сохранить текущий HTMLAudioElement play + Gain(0)→destination (иначе silent decode).  
- Не менять порядок: resume ctx → media source → worklet node connect.  
- При fallback на SP — тот же граф, без ожидания module.  
- Метрика `capture_gap` (см. §6): wall-clock vs ожидаемые samples с момента `processor connected` / first process.

**Не обещать** нулевой gap на весь join room до появления remote track — только отсутствие *дополнительных* щелей относительно SP после connected.

### 3.3. suspend / resume AudioContext

| Событие | Поведение |
|---------|-----------|
| `ctx.state === "suspended"` при старте | `await ctx.resume()` как сейчас |
| Suspend mid-session (редко в headless) | `process` не вызывается → нет PCM; после resume — продолжение без пересоздания node |
| `releaseCapturer` | disconnect worklet/SP, mute, stop audioEl, `ctx.close()`, revoke blob URL при refcount 0 |
| `set_pcm_capture=false` | drop в `jazzScribeSend` binding (как сейчас) — worklet может продолжать крутиться или отключаться; **v1:** оставить drop на binding (минимум изменений) |

## 4. Флаг / фолбэк / откат

### 4.1. Выбор пути

| Режим | Условие |
|-------|---------|
| `auto` (default) | Worklet если `typeof AudioWorkletNode === "function"` и `ctx.audioWorklet`; иначе SP |
| `worklet` | Только worklet; при fail → log event + fallback SP (или fail closed — **Q1**) |
| `scriptprocessor` | Принудительно SP (откат) |

**Сигналы (рекомендация):**

- Env page/bridge: `JAZZ_PCM_CAPTURER=auto|worklet|scriptprocessor` (читается в Node, прокидывается в `cfg` `__jazzScribeStart`).  
- Опционально CLI live: `--pcm-capturer` → тот же env/cfg (без PS ternary/`??` в обёртках).

Feature detect + явный force-SP = documented fallback (#56).

### 4.2. Откат релиза

- Logic-пакет со старым `join_host.bundle.js` (только SP) — мгновенный rollback capturer.  
- Или новый bundle с `JAZZ_PCM_CAPTURER=scriptprocessor` без пересборки кода пути SP.  
- Вендорный SP SDK не затрагивается.

Default после merge: **`auto`** (worklet-first). Kill-switch для field: env force SP.

## 5. Совместимость формата кадров (protocol)

**Инвариант — не менять:**

| Слой | Контракт |
|------|----------|
| Page → Node | `{ type: "pcm", participant_id, sample_rate: 16000, pcm_b64 }` |
| Node → Python | `pcm_frame`, `encoding: pcm_s16le`, `sample_rate`, `seq`, `data_b64` |
| ASR input | mono int16 LE @ **16000** |

Worklet **не** меняет transport.py / ipc.mjs message types. Меняется только источник float32 до существующего `floatToPcm16` + b64.

Размер payload кадра может слегка отличаться от 4096@hw→resample (если ring не выровнен) — Python/VAD это допускает (variable chunk). Цель v1 — сохранять ~4096@ctx.rate как сейчас.

## 6. Тесты

### 6.1. Unit без браузера (CI Linux/Windows runner)

| Тест | Содержание |
|------|------------|
| Ring / accumulate | Нарезка float32 quantum 128 → emit каждые 4096; остаток после stop |
| Transfer semantics | mock postMessage path (чистая JS функция, вынесенная из worklet source string) |
| Capturer mode resolve | `auto`/`worklet`/`scriptprocessor` + fake feature flags |
| pcm_math регрессия | уже есть — не ломать |

Worklet class как строка: тестировать **извлечённые pure functions** (accumulate), не весь AudioWorkletProcessor в jsdom.

### 6.2. Регрессия dual_join / smoke

| Тест | Где | Что |
|------|-----|-----|
| Обновить `pcm_capture_smoke` | bridge test + Chromium если установлен | Путь Worklet: oscillator→MediaStream→Worklet→RMS > 0; skip без browser |
| dual_join | существующий harness | Не ломать launcher; spike host перевести на тот же capturer API / флаг |
| Package smoke | CI | `join_host.bundle.js` собирается, zip logic/full OK |

### 6.3. Gaps — метрика

**Определение:** на интервале `[t0, t1]` после first `process` / first PCM frame:  
`expected_samples = (t1-t0) * sampleRate` (ctx или 16000 после resample — фиксировать в тесте),  
`gap_ratio = 1 - received_samples/expected_samples` (clamp ≥0).

| Проверка | Среда |
|----------|--------|
| Synthetic MediaStream + Worklet, gap_ratio ниже порога (напр. < 0.02 на 2–3 s) | Chromium в CI **если** browser установлен; иначе skip |
| Live room / dual_join non-silent + gap | **Только** реальный Chromium; Windows portable у владельца — не выдавать Linux mock за field |
| SP vs Worklet side-by-side gap | Опционально local; не блокер CI |

**Честность:** нет Windows PS 5.1 / живой комнаты в агентной VM — field gap цифры помечать «требует прогона владельца».

## 7. План реализации (для разработчика; не этот PR)

1. Вынести pure accumulate + worklet source string; unit tests.  
2. `capturePcm`: ветка worklet + сохранение SP; cfg/env флаг.  
3. Пересобрать `join_host.bundle.js`.  
4. Зеркало spike / dual_join.  
5. Расширить `pcm_capture_smoke` (worklet).  
6. Документировать fallback в runbook (коротко).  
7. PR; CI package smoke; live non-silent при наличии секретов.

## 8. Открытые вопросы владельцу / разработчику

| ID | Вопрос |
|----|--------|
| **Q1** | При `worklet` force и ошибке `addModule`: обязательный fallback на SP или hard-fail сессии? |
| **Q2** | Default после merge: `auto` (рекомендация) или сразу force `worklet`? |
| **Q3** | CLI `--pcm-capturer` в v1 или только env `JAZZ_PCM_CAPTURER`? |
| **Q4** | Порог `gap_ratio` для CI (предложение 0.02 на 2 s synthetic) — ок? |
| **Q5** | Нужно ли в v1 переносить resample внутрь worklet или оставить на main (рекомендация: main)? |
| **Q6** | Spike/dual_join: общий модуль capturer vs copy-paste worklet load — предпочтение команды? |

## 9. Блокеры / не проверено здесь

- Живой SaluteJazz + Windows portable gap/RTF — нет доступа.  
- Поведение AudioWorklet quantum на конкретном Playwright Chromium portable pin — подтвердить smoke.  
- Влияние DLP/CPU на worklet vs SP — не измерено.

## 10. Откат design PR

Только документ; удаление/revert файла design не влияет на runtime.
