# Design: профиль RSS Windows + расширение run_meta (бизнес-задача #29, issue #52)

Дата: 2026-12-10 (Europe/Moscow).  
Статус: **design** (реализация в PR #213; `JAZZ_ASR_UNLOAD_IDLE_S` отложен в backlog — unload без reload).  
Трекер: SAV-130.  
Репозиторий: `ca11mebaraka/jazz-scribe` (`main` @ `468df67` на момент чтения).  
Связанные: GitHub [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52); частично уже сделано в wave 11 (`peak_rss_mb` / `p50_latency_ms` / `max_latency_ms` для **процесса Python**).  
Не в scope: macOS-ветки `#208` / `#209` / `#211` / `macos/mvp-combined`; bump версии / `CHANGELOG.md` / `docs/release-notes/`.

Контекст заказчика: рабочий Windows-ноут, DLP-агент занимает ОЗУ; нужны (1) ручки снижения RSS **без потери качества ASR**, (2) в `run_meta.json` — utterance latency и peak RSS **дерева** процессов (Python + Node-bridge + Chromium), не только `python.exe`.

## 0. Что уже есть в коде (проверено чтением)

| Область | Факт |
|---------|------|
| Issue #52 acceptance (частично) | `MeetingPipeline.metrics_snapshot()` пишет `p50_latency_ms`, `max_latency_ms`, `latency_sample_count`, `peak_rss_mb`, `rss_mb`; per-chunk `latency_ms` в `events.jsonl` (`asr_chunk`). Тест: `tests/test_run_meta_asr_metrics.py`. User-guide §7 таблица полей. |
| Источник RSS | `jazz_scribe.asr.runtime_memory.rss_mb()`: Linux VmRSS; Windows **только текущий процесс** через `GetProcessMemoryInfo` → `WorkingSetSize` (ctypes, typed argtypes). **Нет** обхода детей. |
| `release_asr_caches` | GC + optional `malloc_trim` (Linux); **явно не выгружает модель**. Частота: `JAZZ_ASR_RELEASE_EVERY` (default `2`). |
| Профили | `--asr-profile fast\|balanced\|quality` → GigaAM `v2_ctc` / `v2_rnnt` / `v2_rnnt` или Whisper small/medium/turbo (`asr/profiles.py`, `asr/config.py`). |
| Low-memory | `--asr-low-memory` меняет Whisper turbo→medium, medium→small — **это компромисс качества**, не «без потери». |
| Очередь | `MeetingPipeline.max_queued_audio_seconds` default **300**; CLI флаг есть у sim/stress/long/chaos, **у `live` не проброшен** (`live.py` создаёт pipeline без аргумента → default 300). |
| Окно сегмента | `live --window-seconds` default **20** (VAD max utterance). |
| GigaAM longform | `AsrConfig.gigaam_chunk_s=20`, `gigaam_chunk_overlap_s=0.5`, `gigaam_chunk_pause_snap_s=1.0` — CLI live-ручек под эти поля **нет** (только dataclass). |
| Bridge | `subprocess.Popen([...node..., src/index.mjs...])` в `live.py`; PID доступен как `bridge.pid`. Chromium — потомки Node/Playwright. Selftest уже умеет `taskkill /PID /T` (`selftest/dual_join.py::kill_process_tree`). |
| psutil | **Не** в `pyproject.toml` dependencies (ядро зависит только от `tzdata` на Windows). |
| Schema run_meta | Поля **additive**; отдельного `schema_version` / `metrics_schema_version` **нет**. Legacy fixtures: `tests/fixtures/compat_0_1/run_meta_v0_1_*.json`, `upgrade_0_1_21/run_meta.json` без latency/RSS. |
| `p95` | **Не** считается; есть median (`p50`) и `max`. |
| Дерево процессов | **Не** измеряется; `peak_rss_mb` = HWM WorkingSet **self**. |

Вывод: issue #52 «presence of keys» для Python-процесса закрыт кодом; **gap задачи #29** — дерево RSS + осмысленные ручки под DLP + p95 + явная схема/совместимость + проброс лимита очереди в `live`.

## 1. Цели и границы

### 1.1. Цели

1. Оператор на Windows может снизить RSS live/selftest конфигурацией (CLI / env / при необходимости TOML), понимая эффект на RSS и на качество.
2. После `finish` в `meetings/<id>/run_meta.json` есть агрегаты utterance latency (`p50`/`p95`/`max`) и peak RSS **self + дерево bridge/Chromium**.
3. Старые `run_meta` и потребители (protocol CLI, upgrade-path тесты, внешние парсеры) не ломаются.
4. Без `psutil`, без админа, portable Python/ctypes.

### 1.2. Вне scope

- macOS process accounting / ветки macos.
- Authenticode, смена torch pin, вынос Chromium.
- Закрытие #52 через `[DONE]` в заголовке (запрещено правилом заказчика).
- Этот design-агент **не** пишет код и **не** мержит.

### 1.3. Правило закрытия issue

Исполнитель реализации **сразу при merge PR** закрывает GitHub #52 комментарием со ссылкой на PR. **`[DONE]` в заголовке вместо close запрещено.** (Агентный GitHub App historically 403 на PATCH issues — если снова 403, закрывает владелец по комментарию исполнителя; не маскировать заголовком.)

## 2. Формат полей `run_meta` (метрики)

### 2.1. Версия схемы метрик

Добавить **additive** поле:

| Поле | Тип | Значение |
|------|-----|----------|
| `metrics_schema_version` | int | **`2`** для этой поставки |

Правила:

- Отсутствие поля = legacy (wave 11 / раньше) — читатели трактуют как schema ≤1.
- Писатель всегда ставит `2` после внедрения.
- Потребители: игнорировать неизвестные ключи; не требовать `metrics_schema_version`.
- Breaking rename существующих ключей **запрещён** в schema 2.

Почему не `1→` reuse: wave 11 уже опубликовал смысл `peak_rss_mb` = self. Schema 2 документирует расширение и новые ключи дерева, не меняя семантику старых.

### 2.2. Latency (utterance / ASR chunk)

Определение **не менять**: `latency_ms = (t_end_transcribe − t_start_transcribe) * 1000` wall monotonic вокруг `engine.transcribe` (как сейчас в `pipeline._transcribe_and_flush`). Это **ASR compute latency**, не e2e «конец речи → финальный текст в комнате».

| Поле | Единица | Смысл | Schema |
|------|---------|-------|--------|
| `p50_latency_ms` | ms, float 1 decimal | median выборки (как сейчас `statistics.median`) | 1+ |
| `p95_latency_ms` | ms, float 1 decimal | **новое**: percentile 95 по той же deque | 2+ |
| `max_latency_ms` | ms, float 1 decimal | max выборки | 1+ |
| `latency_sample_count` | int | число семплов | 1+ |

Алгоритм p95 (норматив):

1. `samples = sorted(list(_latency_ms_samples))` (уже capped `RTF_SAMPLE_CAP=512`).
2. Если пусто → все latency-агрегаты `null`.
3. Индекс: `i = min(len-1, max(0, ceil(0.95 * len) - 1))` (nearest-rank, стабильный для малых N).
4. Записать `round(samples[i], 1)`.

Per-event: без изменений — `events.jsonl` `asr_chunk.detail.latency_ms`.

**Не смешивать** с selftest `latency_to_final_p95_ms` (другой контур порогов в `selftest/thresholds.py`).

### 2.3. RSS / RAM

Единицы: **MiB** (1024² байт), float 2 decimals, как сейчас.  
На Windows метрика = **WorkingSetSize** (текущий), peak = max наблюдаемых сэмплов за сессию (не `PeakWorkingSetSize` ОС — чтобы plateau/reclaim были видимы, как VmRSS на Linux).

| Поле | Смысл | Schema | Совместимость |
|------|-------|--------|---------------|
| `rss_mb` | текущий WorkingSet **self** (Python) | 1+ | без изменений |
| `peak_rss_mb` | пик WorkingSet **self** за сессию | 1+ | **семантика сохраняется** (только Python) |
| `rss_before_mb` | self RSS в начале pipeline (сейчас в `_rss_before_mb`, в live `metrics_snapshot` **не** пишется; писать в schema 2) | 2 | уже есть в long-sim meta |
| `rss_growth_mb` | `max(0, peak_rss_mb − rss_before_mb)` self | 2 | как simulator |
| `peak_rss_bridge_mb` | пик суммы WorkingSet процессов в дереве **bridge.pid** (Node + потомки Chromium) | 2 | новое; `null` если bridge нет / probe fail |
| `peak_rss_tree_mb` | пик `(self + tree(bridge))` на одном тике опроса | 2 | новое; главный KPI под DLP |
| `rss_tree_mb` | последний сэмпл дерева (self+bridge) | 2 | диагностика |
| `rss_sample_count` | число успешных tree/self опросов | 2 | |
| `rss_probe` | строка источника: `win_working_set_tree_v1` \| `linux_vmrss_self` \| `unavailable` | 2 | |

**Запрещено** переопределять `peak_rss_mb` как tree — сломает сравнения wave 11 / процедуру #55 / ассерты, ожидающие python-only.

Опционально (не блокер v1 schema 2): `peak_rss_self_peakworkingset_mb` из `PeakWorkingSetSize` для сверки с Диспетчером задач «пик» — только если замеры разработчика покажут путаницу операторов.

### 2.4. Конфиг-снимок в meta (для воспроизводимости)

Писать при `finish` (и в стартовый `write_meta` где уместно):

| Поле | Пример |
|------|--------|
| `asr_profile` | уже есть |
| `window_seconds` | число |
| `max_queued_audio_seconds` | число (сейчас в metrics_snapshot есть) |
| `gigaam_chunk_s` / `gigaam_chunk_overlap_s` / `gigaam_chunk_pause_snap_s` | из AsrConfig |
| `asr_low_memory` | bool |
| `asr_release_every` | int из env |
| `rss_poll_interval_ms` | int фактический |

### 2.5. Обратная совместимость потребителей

| Потребитель | Ожидание | Действие |
|-------------|----------|----------|
| `MeetingStore.read_meta` / merge | dict, неизвестные ключи OK | без изменений API |
| Upgrade fixtures 0.1.x | отсутствие latency/RSS OK | тесты не должны требовать schema 2 на legacy |
| User-guide / troubleshooting | обновить таблицу полей (задача Оператора/Доков в том же PR реализации) | |
| Alerts `JAZZ_ALERT_RSS_MB` / `_GROWTH_MB` | сейчас смотрят self metrics | **оставить на self**; отдельно (open Q) порог на `peak_rss_tree_mb` |
| Chaos/long-sim `rss_plateau_delta_mb` | остаётся simulator-specific | не ломать; live может не писать plateau |

## 3. Сбор peak RSS дерева на Windows

### 3.1. Рекомендация: ctypes Toolhelp + GetProcessMemoryInfo (**без psutil**)

Обоснование: `psutil` отсутствует в ядре; portable zip не должен тянуть новую hard-dep ради метрик; уже есть рабочий typed `GetProcessMemoryInfo` для self.

Алгоритм `win_working_set_tree_v1`:

1. Зафиксировать `root_pids = {os.getpid(), bridge.pid?}` (bridge регистрирует pipeline/live watcher).
2. Снимок процессов: `CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS)` → построить parent→children.
3. Собрать множество потомков каждого root (BFS), исключая дубликаты.
4. Для каждого PID: `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` → `GetProcessMemoryInfo` → `WorkingSetSize`.
5. Суммы: `self_mb`, `bridge_tree_mb` (все узлы reachable from bridge.pid, **включая** сам node), `tree_mb = self_mb + bridge_tree_mb` (если python не потомок bridge — обычный случай; если пересечение — не двойной счёт: использовать set PID).
6. Access denied / exited PID → пропуск с счётчиком `rss_probe_skipped`; не валить сессию.
7. Обновить peaks под lock (как сейчас `_peak_rss_mb`).

Linux (для CI паритета, не цель #29): tree через `/proc/<pid>/status` VmRSS + `/proc/<pid>/task` или children из `/proc`; macOS **не трогать** в этом PR.

### 3.2. Альтернативы (отклонены для v1)

| Вариант | Почему не v1 |
|---------|--------------|
| Добавить `psutil` | Новая зависимость в portable; ABI/wheels; избыточно |
| WMI / PowerShell `Get-Process` из Python | Тяжело, медленно, хрупко под PS 5.1 / ExecutionPolicy |
| Только `PeakWorkingSetSize` self | Не видит Chromium; путает с текущим RSS |
| Performance Counters | Сложнее ctypes-контракта |

### 3.3. Частота опроса и накладные расходы

| Параметр | Default | Env override |
|----------|---------|--------------|
| Интервал | **2000 ms** | `JAZZ_RSS_POLL_INTERVAL_MS` (clamp 500…30000) |
| Доп. сэмпл | после `release_asr_caches` / на `finish` | — |
| Выкл. tree | — | `JAZZ_RSS_TREE=0` → только self (как сегодня) |

Ожидаемые накладные (оценка, **не замерено на ноуте заказчика в этом агенте**): Toolhelp snapshot + десятки `OpenProcess` раз в 2 с — обычно ≪1% CPU на idle; на DLP-нагруженной машине проверить замером разработчика. Не опрашивать на каждый ASR chunk (частота чанков выше при multi-speaker).

Регистрация bridge PID: `MeetingPipeline.register_child_root(pid)` / live передаёт `bridge.pid` сразу после `Popen`; при смерти bridge — перестать суммировать (последний peak сохраняется).

Selftest dual-join: регистрировать Node dual-join root аналогично, если пишут `run_meta` через тот же pipeline.

### 3.4. Что не ловится

- Память DLP-агента / других процессов ОС (вне дерева) — только контекст; в meta можно писать `host_avail_ram_mb` из уже существующего `available_ram_mb()` один раз на старте.
- Shared memory / GPU (нет).
- Краткие пики между тиками опроса.
- Процессы, к которым нет `PROCESS_QUERY_LIMITED_INFORMATION` (редко для своих детей).

## 4. Перечень ручек конфигурации

Критерий «без потери качества»: не менять модель/decode profile и не отбрасывать аудио. Ручки, которые **меняют качество или полноту**, помечены явно — их можно оставить, но не продавать как zero-quality-loss.

### 4.1. Zero / near-zero impact на качество ASR (приоритет для DLP-ноута)

| Имя | Default | Где задаётся | Эффект на RSS | Эффект на качество |
|-----|---------|--------------|---------------|--------------------|
| `JAZZ_ASR_RELEASE_EVERY` | `2` | env | чаще GC/trim → ниже плато scratch; модель на месте | нет (модель не выгружается) |
| `JAZZ_RSS_POLL_INTERVAL_MS` | `2000` | env | только overhead метрик | нет |
| `JAZZ_RSS_TREE` | `1` | env | вкл/выкл учёт дерева | нет |
| `--headed` / default headless | headless | CLI live | headed обычно **больше** RSS Chromium | нет на ASR текст |
| (proposal) `--chromium-low-memory` / `JAZZ_CHROMIUM_LOW_MEMORY=1` | off | CLI/env → bridge args | ограничить renderer processes / disable extensions features Playwright | нет на текст; риск стабильности WebRTC — **нужен замер** |
| (proposal) unload idle ASR после N с тишины `JAZZ_ASR_UNLOAD_IDLE_S` | **0 = off** | env | сильно режет RSS в паузах | **latency spike** на следующей реплике (reload); WER тот же после load — «качество текста» ок, UX latency нет |

Рекомендация v1 для «без потери качества»: документировать и экспонировать **release_every**, **tree metrics**, опционально **chromium-low-memory** после замера; unload idle — **opt-in**, default off.

### 4.2. Ручки с возможным влиянием на качество / полноту (нужны, но честно маркировать)

| Имя | Default | Где | RSS | Качество |
|-----|---------|-----|-----|----------|
| `--asr-profile` | `balanced` | CLI | fast ≪ quality (другая модель) | **да**, меняет WER/RTF |
| `--asr-low-memory` | false | CLI | меньше Whisper RSS | **да**, меньшая модель |
| `--window-seconds` | `20` live | CLI | длиннее utterance → больше PCM/буфер на реплику; короче → чаще ASR | косвенно (сегментация) |
| `--max-queued-audio-seconds` | **300** pipeline; **нет на live CLI** | proposal: добавить на `live` + env `JAZZ_MAX_QUEUED_AUDIO_SECONDS` | меньше backlog PCM в RAM | при переполнении — **drop oldest** → потери (`lost_audio_seconds`) |
| `gigaam_chunk_s` / overlap / pause_snap | 20 / 0.5 / 1.0 | AsrConfig; proposal CLI `--gigaam-chunk-seconds` и env | меньший chunk → меньше пик тензоров | stitch/WER longform может сдвинуться (см. ADR pause-snap) |

### 4.3. Что экспонировать в v1 (контракт для Разработчика)

1. **`live --max-queued-audio-seconds`** (+ env override) — сейчас дыра: live всегда 300.
2. Документировать существующие `--asr-profile`, `--window-seconds`, `--asr-low-memory`, `JAZZ_ASR_RELEASE_EVERY` в user-guide как «память».
3. **Не** менять default profile с `balanced` (качество RU).
4. Опциональный **`JAZZ_ASR_UNLOAD_IDLE_S`** за флагом feature, default 0.
5. Chromium low-memory — только после замера разработчика на ноуте с DLP (open Q).

«Пресет» `rss-safe` как один флаг **не** вводить в v1 без решения заказчика (open Q): лучше явные ручки.

## 5. Границы совместимости

| Граница | Правило |
|---------|---------|
| Семантика `peak_rss_mb` | только self навсегда в schema 2 |
| Старые JSON без новых ключей | валидны |
| Windows 10/11 no-admin | Toolhelp + QueryLimited |
| Нет bridge (simulate/offline) | `peak_rss_bridge_mb`/`peak_rss_tree_mb` = null или = self; `rss_probe` отражает режим |
| PowerShell 5.1 | не требуется для метрик (чистый Python); updater/PS не меняем |
| macOS | не реализовывать tree в этом PR; `rss_mb` fallback `ru_maxrss` как сейчас |

## 6. Стратегия отката

| Уровень | Действие |
|---------|----------|
| Runtime | `JAZZ_RSS_TREE=0` → поведение RSS как wave 11 |
| Runtime | не задавать unload idle / chromium-low-memory |
| Runtime | вернуть `--asr-profile balanced`, убрать `--asr-low-memory`, поднять `max_queued` |
| Код | feature flags за env; при регрессии CI — revert PR; schema 2 ключи остаются additive (читатели их игнорируют) |
| Данные | старые meetings не мигрируем |

## 7. План реализации (для следующих ролей, без кода здесь)

| Роль | Задачи | Файлы (ориентир) |
|------|--------|------------------|
| Разработчик | `rss_mb_tree`, poller, register bridge pid; p95; meta schema 2; live `--max-queued-audio-seconds`; тесты | `asr/runtime_memory.py`, `pipeline.py`, `live.py`, `cli.py`, `tests/test_run_meta_asr_metrics.py`, новый `tests/test_rss_tree_windows.py` (mock ctypes) |
| Замеры (уже идут) | На Windows-ноуте: self vs tree vs Task Manager; эффект ручек при DLP | артефакты в `docs/verification/` или internal — **не** выдумывать цифры |
| QA | assert ключей schema 2; mock tree; compat fixtures; не требовать tree>self на Linux CI без bridge | |
| Оператор/доки | user-guide таблица полей; troubleshooting DLP/RSS; не трогать release-notes/version в этом тикете если так сказано | `docs/runbook/user-guide-ru.md`, `troubleshooting-ru.md` |
| Исполнитель merge | закрыть #52 комментарием+close при merge | |

## 8. Открытые вопросы

| ID | Вопрос | Зачем |
|----|--------|-------|
| **Q1** | Подтвердить цифры self vs Node vs Chromium vs DLP на ноуте владельца (замер разработчика). Без них нельзя честно ранжировать ручки. | Приоритет chromium-low-memory vs unload vs queue |
| **Q2** | Нужен ли единый пресет `--rss-profile soft` или только отдельные флаги? | UX |
| **Q3** | Alert на `peak_rss_tree_mb` (`JAZZ_ALERT_RSS_TREE_MB`) в том же PR или позже? | live_alerts |
| **Q4** | Default `max_queued` для live снизить с 300 (например 120) или только экспонировать флаг с тем же default? | Полнота vs RSS |
| **Q5** | Разрешён ли opt-in unload idle при паузах (качество текста то же, latency reload)? | «без потери качества» формулировка заказчика |
| **Q6** | Нужен ли `p95` ещё и для RTF (`p95_rtf`) симметрично? | scope creep |
| **Q7** | Dual-join selftest: тот же tree probe или достаточно live? | объём |
| **Q8** | Если GitHub App снова 403 на close #52 — владелец закрывает вручную по комментарию? | процесс |

## 9. Что нельзя выдать за проверенное

В этой среде агента:

- **Нет** доступа к Windows PowerShell 5.1 / ноуту заказчика с DLP — полевые RSS/latency цифры **не** снимались здесь.
- Накладные Toolhelp @ 2 с — оценка, не бенчмарк.
- Эффект конкретных Chromium flags на SaluteJazz WebRTC — **не** проверен.
- Частичная готовность #52 (python peak/latency) подтверждена кодом и тестами на `main`; закрытие issue **ещё не** сделано (state open на момент чтения).

Секреты комнаты/токены в design не используются и не печатаются.
