# Design: реальные замеры ASR latency на Windows (бизнес #33, issue #55)

Дата: 2026-12-11 (Europe/Moscow).  
Статус: **design only** (код реализации не входит).  
Трекер: SAV-134.  
Репозиторий: `ca11mebaraka/jazz-scribe` (`main` @ `9a60687` на момент чтения).  
Issue: [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55).  
Связанные: [`docs/verification/windows-asr-latency-procedure-ru.md`](../verification/windows-asr-latency-procedure-ru.md) (partial wave 11), run_meta schema 2 (`METRICS_SCHEMA_VERSION=2`, `p95_latency_ms`), selftest offline/live metrics, `scripts/measure_gigaam_cpu_rtf.py`, `scripts/measure_rss_components.py`.  
Не в scope: AudioWorklet / issue #56 / задача #31; macOS-ветки; bump версии / `CHANGELOG.md` / `docs/release-notes/`.

## 0. Контекст и честность

Acceptance #55: процедура + **цифры** `fast`/`balanced` на reference laptop + артефакты в `docs/verification/`.

Сейчас есть runbook-процедура, но **таблица результатов пустая**. Агентная Linux VM **не** заменяет Windows-цифры. В этом design-агенте **нет** Windows PowerShell 5.1 и **нет** доступа к ноуту владельца — любые числа ниже помечать нельзя как измеренные; только методика.

**Правило:** синтетика / CI / mock **не** выдаются за «живые замеры». В отчёте поле `run_kind` + `host` обязательны.

## 1. Что уже есть в коде (проверено чтением)

| Источник | Что даёт | Ограничение для #55 |
|----------|----------|---------------------|
| `MeetingPipeline._transcribe_and_flush` | `latency_ms`, `rtf` на сегмент; агрегаты `p50_latency_ms`, **`p95_latency_ms`**, `max_latency_ms`, `median_rtf`, `latency_sample_count`; `metrics_schema_version=2` | Таймер `started`→`ended` включает **`asr.transcribe` + `polish_asr_text`**. Это **не** e2e «конец речи → финальный текст» (нет VAD end / queue wait в `latency_ms`). Queue wait — отдельно (`note_queue_lag` / `max_queue_lag_seconds`). |
| `events.jsonl` `asr_chunk` | per-chunk `latency_ms`, `rtf`, `audio_seconds`, `polish` bool | Нет отдельного `polish_ms` / `asr_only_ms`. |
| Selftest offline | `latency_to_final_ms` {p50,p95}, `rtf` = asr_seconds/audio_seconds | Другой контур (корпус fixtures); percentile idx через `round`, не `ceil` как schema 2 nearest-rank. |
| Selftest live dual-join | `latency_to_final_ms` часто из spike `latencyToFirstEnergyMs` | Это latency до энергии, **не** ASR utterance final. |
| `scripts/measure_gigaam_cpu_rtf.py` | RTF GigaAM на WAV, thread pin | Linux-ориентир; не матрица polish/chunk; не Windows host block. |
| `windows-asr-latency-procedure-ru.md` | A long-sim / B live mock / C live room | Ручной; нет JSON schema отчёта; нет матрицы polish×chunk; таблица пустая. |
| Fixtures WAV | `src/jazz_scribe/selftest/fixtures/audio/{smoke_ru,meeting_ru,hard_terms_ru,fast_speech_ru,multi_speaker_ru}/` | Синтетика/корпус — допустимы как **калибровка**, не как единственный «живой» результат. |

## 2. Определения метрик (норматив для #55)

### 2.1. Слои latency (не смешивать)

| ID | Имя | Определение | Единица |
|----|-----|-------------|---------|
| L1 | `asr_only_ms` | Wall monotonic только вокруг `engine.transcribe` (без polish) | ms |
| L2 | `polish_ms` | Wall вокруг `polish_asr_text` (0 если `--no-asr-polish`) | ms |
| L3 | `asr_plus_polish_ms` | L1+L2 (= текущий смысл `latency_ms` в pipeline при включённом polish) | ms |
| L4 | `queue_wait_ms` | Время сегмента в очереди async ASR (`enqueued_at` → start transcribe); 0 для sync | ms |
| L5 | **`utterance_e2e_ms`** | От **момента готовности сегмента** (конец VAD/fixed window = enqueue time) до записи финальной строки транскрипта после polish | ms ≈ L4+L3 |

**Целевая «задержка фразы» для заказчика (#55 / формулировка задачи):** **L5** (`utterance_e2e_ms`), плюс разложение L1/L2 чтобы видеть влияние полировки.

**Не обещать без доп. инструментирования:** сетевая/bridge задержка WebRTC → PCM (вне pipeline). Для live room это отдельный слой; v1 harness фокусируется на L1–L5 после появления сегмента.

### 2.2. RTF

| ID | Формула | Примечание |
|----|---------|------------|
| R1 | `rtf_asr = asr_only_wall_s / audio_seconds` | Чистый compute ASR |
| R2 | `rtf_pipeline = (asr_only+polish)_wall_s / audio_seconds` | Ближе к текущему `rtf` в events |

В отчёте #55 публиковать **R1** как основной RTF; R2 — опционально для сравнения с `run_meta.median_rtf`.

Агрегаты по прогону: `median` / `p50` / `p95` / `max` через **`percentile_nearest_rank`** из `runtime_memory.py` (как schema 2), чтобы совпасть с live `run_meta`.

### 2.3. Матрица прогонов

**Профили ASR (CLI):** `fast`, `balanced` (обязательно). `quality` — опционально (Whisper turbo path; issue упоминал turbo — в продукте это `quality` для Whisper, а RU auto на balanced = GigaAM `v2_rnnt`).

**Полировка:** `polish=on` (default) vs `polish=off` (`--no-asr-polish`).

**Чанки / окно** (два независимых рычага):

| Ось | Значения матрицы v1 | Смысл |
|-----|---------------------|--------|
| `--window-seconds` | `8`, `20` (default live), `30` | max utterance / fixed window |
| `gigaam_chunk_s` (если engine gigaam) | `10`, `20` (default), `25` | longform stitch внутри движка |

Минимальный обязательный набор для закрытия цифр #55 на ноуте владельца:

1. `fast` × polish on/off × `window=20` × default gigaam chunk  
2. `balanced` × polish on/off × `window=20` × default gigaam chunk  
3. `balanced` × polish on × `window∈{8,20,30}` (влияние размера чанка/окна)  
4. Опционально: `balanced` × `gigaam_chunk_s∈{10,20,25}` при фиксированном window=20  

Каждая ячейка: ≥1 прогон; для p95 желательно ≥20 сегментов (иначе в отчёте `confidence=low`).

### 2.4. Виды прогона (`run_kind`)

| `run_kind` | Описание | Можно ли ставить в «цифры #55» |
|------------|----------|--------------------------------|
| `fixture_offline` | WAV из selftest fixtures / локальная папка | Только как **калибровка / план**; в заголовке «не живой» |
| `long_sim` | `long-meeting-sim` | Синтетика; не «живая комната» |
| `live_mock` | `live --mock` | Bridge без SaluteJazz; не комната |
| `live_room` | Реальная комната 5–10 мин | **Да**, если заполнен `host` + секреты не в отчёте |
| `ci_mock` | pytest / mock ASR | Никогда не «Windows field» |

Issue #55 просит «realistic room audio (not only synthetic)» — итоговый verification note обязан содержать хотя бы один `live_room` **или** явно статус «live_room не прогнан; цифры только fixture/long_sim — **не закрывает** acceptance полностью».

## 3. Формат выходных данных

### 3.1. Schema отчёта

Файл: `docs/verification/windows-asr-latency-<YYYY-MM-DD>/report.json` (+ `report.md` рендер).

```json
{
  "schema_version": 1,
  "task": "33",
  "issue": 55,
  "generated_utc": "2026-12-11T00:00:00Z",
  "honesty": {
    "windows_ps51_available": false,
    "field_machine": false,
    "note": "План/шаблон: цифры не измерены на Windows-хосте владельца"
  },
  "host": {
    "os": "Windows 11 …",
    "cpu": "…",
    "ram_gb": null,
    "portable_version": "0.1.xx",
    "asr_engine": "gigaam|faster_whisper|auto",
    "asr_model": "v2_rnnt|…",
    "dlp_present": null
  },
  "runs": [
    {
      "run_id": "balanced-polish-on-w20",
      "run_kind": "fixture_offline",
      "profile": "balanced",
      "polish": true,
      "window_seconds": 20.0,
      "gigaam_chunk_s": 20.0,
      "meeting_id": "…",
      "segment_count": 0,
      "metrics": {
        "asr_only_ms": {"p50": null, "p95": null, "max": null, "median_rtf": null},
        "polish_ms": {"p50": null, "p95": null, "max": null},
        "asr_plus_polish_ms": {"p50": null, "p95": null, "max": null},
        "utterance_e2e_ms": {"p50": null, "p95": null, "max": null},
        "queue_wait_ms": {"p50": null, "p95": null, "max": null},
        "run_meta_mirror": {
          "metrics_schema_version": 2,
          "median_rtf": null,
          "p50_latency_ms": null,
          "p95_latency_ms": null,
          "max_latency_ms": null
        }
      },
      "source_audio": {"kind": "fixture_corpus", "id": "meeting_ru", "paths": []},
      "measured": false
    }
  ]
}
```

Правила совместимости:

- `schema_version` отчёта **1** (отдельный от `run_meta.metrics_schema_version`).
- `run_meta_mirror` — копирует фактические поля schema 2 после прогона (без ломки семантики `peak_rss_*`).
- Старые пустые таблицы в procedure.md остаются валидны; новый JSON — источник истины.

### 3.2. MD-отчёт

Кратко: host block; таблица ячеек матрицы; колонка `measured` yes/no; блок «не измерено / требует прогона на машине владельца»; ссылки на `meetings/<id>/run_meta.json` (без секретов).

## 4. Скрипт прогона для владельца (контракт; код позже)

### 4.1. Компоненты

| Компонент | Роль |
|-----------|------|
| `scripts/measure_asr_latency_windows.py` | Ядро: матрица, чтение/запись report.json, вызов pipeline/engine, агрегаты nearest-rank |
| `scripts/measure-asr-latency-windows.ps1` | Тонкая обёртка **PowerShell 5.1**: без `??`, без ternary; `ExecutionPolicy Bypass`; вызывает portable `runtime\python\python.exe` |
| `scripts/measure-asr-latency-windows.cmd` | Двойной клик / `cmd` → ps1 |

Паттерн как у `measure_rss_components.py` + cmd/ps1 wrappers (если есть) / `update-jazz-scribe.cmd`.

### 4.2. Входы

- **Без секретов в argv.** Для `live_room` — только env `.env` (ключи не в report).
- Аудио:
  - default калибровка: корпус `meeting_ru` + `smoke_ru` из fixtures (копируются/указываются путём);
  - опционально: `--wav-dir` пользователя (16 kHz mono pcm wav preferred; иначе prepare_pcm_for_asr);
  - `live_room`: без wav, реальная речь.
- Флаги: `--profile`, `--polish on|off|both`, `--windows 8,20,30`, `--gigaam-chunks 10,20,25`, `--run-kind`, `--out-dir`.

### 4.3. Запуск на DLP-ноуте без admin

```bat
REM из каталога portable (вне Program Files)
scripts\measure-asr-latency-windows.cmd --run-kind fixture_offline --out-dir docs\verification\windows-asr-latency-YYYY-MM-DD
```

Требования: уже `fetch-models` для профиля; закрыть лишний софт; отметить DLP в host.dlp_present вручную или probe.

Автозаполнение `host.os/cpu`: `platform` / WMI best-effort; при сбое — поля `null` + ручной ввод в MD.

### 4.4. Инструментирование кода (для Разработчика; не в этом PR design-only)

Чтобы L1/L2/L5 были честными, минимальный follow-up в pipeline (отдельный commit реализации):

1. Засечь `t0` перед `transcribe`, `t1` после, `t2` после polish.  
2. Писать в `asr_chunk.detail`: `asr_only_ms`, `polish_ms`, `latency_ms` (=t2−t0, back-compat).  
3. Для e2e: передавать `enqueued_at` в `_transcribe_and_flush` (async уже имеет) → `utterance_e2e_ms = t2 − enqueued_at`.  
4. Агрегаты в `run_meta` schema **3** (additive): `p50_asr_only_ms`, `p95_polish_ms`, `p50_utterance_e2e_ms`, … **или** только в отдельном report.json без bump schema — **рекомендация v1 harness:** считать L1/L2/L5 в measure-скрипте через instrumented path / events, а `run_meta` schema 2 оставить как mirror; bump schema 3 — если поля нужны в каждом live (open Q1).

## 5. Границы честности

| Скрипт гарантирует | Не гарантирует |
|--------------------|----------------|
| Одинаковые определения L1–L5 / R1 при instrumented path | Что CI Linux = Windows DLP-ноут |
| Явный `run_kind` + `measured` bool | E2E комнаты без участия владельца |
| Зеркало schema 2 полей если прогон через pipeline.finish | Что fixtures = realistic room |
| Отказ писать выдуманные числа (`null` + `measured:false`) | Стабильность RTF при тепловом троттлинге/DLP |

В MD: секции **«Измерено на Windows»** vs **«План / требует прогона»** визуально разделить. CI-прогон measure-скрипта с mock ASR помечает `run_kind=ci_mock`, `measured=false` для field-таблицы.

## 6. Откат и тесты

### 6.1. Откат

- Design/скрипт аддитивны; выключение = не запускать cmd.  
- Если instrumented pipeline: feature не меняет UX; старые читатели игнорируют новые event fields.  
- Не трогать AudioWorklet (#56).

### 6.2. QA в CI (Linux / windows-latest где есть)

| Тест | Где |
|------|-----|
| Schema validate report.json (fixture) | pytest |
| Percentile nearest-rank совпадает с `percentile_nearest_rank` | unit |
| Measure script dry-run mock ASR → `run_kind=ci_mock`, numbers numeric, `honesty.field_machine=false` | pytest |
| PS1 синтаксис / парсинг args без `??` | Pester pwsh (≠ 5.1 — пометить) |
| Не требует сети/секретов | CI |

### 6.3. Только у владельца

- Заполнение host + матрица на portable Windows.  
- Хотя бы один `live_room` или явный defer acceptance.  
- PowerShell **5.1** smoke обёртки (агент/CI pwsh7 не засчитывается).  
- Evidence commit/PR в `docs/verification/windows-asr-latency-<date>/` (числа + md); issue #55 закрывает **исполнитель при merge** того PR, что приносит **измеренные** цифры (не design-only), комментарием-ссылкой; при 403 — координатору/владельцу. `[DONE]` в заголовке запрещён.

## 7. План ролей

| Роль | Работа |
|------|--------|
| Архитектор | Этот design (+ store copy) |
| Разработчик | Скрипт + ps1/cmd; optional pipeline L1/L2/L5 fields; обновить procedure.md → ссылка на скрипт |
| QA | CI тесты честности schema; чеклист владельца |
| Владелец | Прогон на DLP-ноуте; не коммитить секреты |

## 8. Открытые вопросы владельцу

| ID | Вопрос |
|----|--------|
| **Q1** | Нужен ли bump `run_meta` → schema 3 с L1/L2/L5 в каждом live, или достаточно отдельного `report.json` harness? |
| **Q2** | Обязателен ли `live_room` для закрытия #55, или достаточно fixture+long_sim на Windows portable? (текст issue: not only synthetic) |
| **Q3** | Какие WAV считать «reference» кроме fixtures — есть ли запись реальной встречи (без секретов) для `--wav-dir`? |
| **Q4** | Матрица: обязателен ли `quality`/Whisper turbo, или только `fast`/`balanced` (GigaAM RU)? |
| **Q5** | Фиксировать ли `OMP_NUM_THREADS` / affinity как в `measure_gigaam_cpu_rtf.py` для сравнимости? |
| **Q6** | DLP: замерять на «обычном» фоне или просить временно снизить нагрузку агента? |

## 9. Блокеры

1. **Нет Windows PS 5.1 / ноута владельца в этой среде** — цифры field не получить здесь.  
2. Текущий `latency_ms` смешивает ASR+polish и не равен e2e utterance — без лёгкого инструментирования отчёт L1/L2/L5 неполный (можно v0: только mirror schema 2 + честная оговорка).  
3. Профиль ASR в штате команды отсутствует (internal note SAV-134) — нужен апрув матрицы у владельца (Q2–Q4).

## 10. Что не проверено здесь

- Реальный прогон portable на Windows.  
- Величина `polish_ms` vs `asr_only_ms` на GigaAM (ожидание: polish ≪ ASR, но не измерено).  
- Влияние DLP на RTF.  
- PS 5.1 поведение обёртки (только спецификация синтаксиса).
