# План клиентской приёмки — Windows

Документ для **владельца** и **локального ИИ-агента** на **Windows 10/11**.  
Оболочка целевая: **Windows PowerShell 5.1** (не только pwsh 7). Без Elevation / admin для portable-сценариев.

Продукт live: **SaluteJazz** через bridge (`@salutejs/jazz-sdk-web`, каталог `bridge/`) и CLI `jazz-scribe.cmd live` (`src/jazz_scribe/live.py`). Других ВКС-платформ в продукте нет.

Параллельный macOS-план: `docs/verification/client-acceptance-macos-ru.md` — **та же** схема `acceptance-report.json`. В этом файле macOS не править.

**Честно:** этот план **написан в облачном агенте без живого Windows и без прогона на PowerShell 5.1**. Кейсы и команды сверены с tip `main`; PASS/FAIL на ноутбуке заказчика заполняет только локальный агент/владелец. Не прикладывать аудио/видео реальных встреч и не писать секреты в отчёт.

Сверка live: `docs/live-operator-runbook-ru.md`, `src/jazz_scribe/live.py`, `src/jazz_scribe/cli.py`, `bridge/src/sdk_session.mjs`, `bridge/package.json`.

---

## 0. База: что на `main`, что требует открытых PR

| Ref | Commit | Версия |
|-----|--------|--------|
| `origin/main` (сверка 2026-12-21) | после [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261) / [#263](https://github.com/ca11mebaraka/jazz-scribe/pull/263) / [#265](https://github.com/ca11mebaraka/jazz-scribe/pull/265) @ `fbcb49bf`; пакет → **0.1.38** | **0.1.38** (`pyproject.toml` / `src/jazz_scribe/__init__.py`) — предшествующий shipped tag был **0.1.37** |

### Уже в `main` (колонка «Требует PR» = `main` / «—»)

| PR | Что даёт |
|----|----------|
| [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) (`4b567ca`) | Portable Ollama CLI + GigaChat via `protocol --provider`; **пин zip PLACEHOLDER** → install/serve/pull = BLOCKED до owner pin |
| [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) (`8e76710`) | Windows ASR latency harness (`scripts/measure-asr-latency-windows.cmd`) |
| [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) (`80a0a3f`) | AudioWorklet + ScriptProcessor (`JAZZ_PCM_CAPTURER`) |
| [#222](https://github.com/ca11mebaraka/jazz-scribe/pull/222) (`9a4432d`) | Epic M1 docs closeout (docs-only) |
| [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) (`c3e8e9c`) | `/scribe start\|stop\|note` + `manual_notes.jsonl` |
| [#232](https://github.com/ca11mebaraka/jazz-scribe/pull/232) (`d891227`) | preflight грузит `.env`; `live --mock` без `JAZZ_SDK_KEY` (WARN, не FAIL); Windows `_pid_alive` без `os.kill(pid,0)` |
| [#233](https://github.com/ca11mebaraka/jazz-scribe/pull/233) (`a5e4afa`) | release **0.1.34** portable surface (`llm`, `/scribe start\|note\|stop`) |
| [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) (`6ccb867`) | `evals dashboard` MVP → WIN-DASH-\* на tip |
| [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261) (`046fa20`) | GigaAM `set_profile`: при лаге `balanced`/`quality` → `fast` перезагружает `v2_ctc`; issue [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) **closed** |

### Ещё **не** в `main`

Открытых packaging-блокеров для Windows tip-кейсов нет (dashboard #224 влит; #61 **closed**). Черновики [#216](https://github.com/ca11mebaraka/jazz-scribe/pull/216) / [#219](https://github.com/ca11mebaraka/jazz-scribe/pull/219) **не** закрывать.  
**#59 под 0.1.38:** [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) **closed**, код GigaAM `set_profile` в `main` через [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261). Не выдавать PASS «lag на живой встрече исправлен» без field evidence. Audit [#235](https://github.com/ca11mebaraka/jazz-scribe/issues/235)/[#236](https://github.com/ca11mebaraka/jazz-scribe/issues/236) — **closed** после Dot VERIFIED (2026-12-14).

**Правило «Требует PR»:** `main` / «—» → код на tip; при отсутствии нужной подкоманды на checkout — **BLOCKED** (не FAIL), в `notes` указать `blocked_by_pr=#N`.

---

## 1. Жёсткие правила

1. Live-кейсы = **SaluteJazz** (`jazz-scribe.cmd live` + env `JAZZ_SDK_KEY` / `JAZZ_ROOM_URL` или `JAZZ_ROOM_ID`+`JAZZ_ROOM_PASSWORD`; preflight читает `.env` рядом с install — #232). Синтетика / `live --mock` **не** дают customer PASS для WIN-LIVE-\* (для mock ключ SDK не обязателен). **Не** прикладывать записи встреч в evidence.
2. Секреты (`JAZZ_SDK_KEY`, `JAZZ_LLM_API_KEY`, GigaChat, токены) — **никогда** в `acceptance-report.json`, логах, скриншотах, issue/PR.
3. **BLOCKED ≠ FAIL.** Нет комнаты SaluteJazz / MITM-стенда / credentials / owner pin Ollama / артефакта релиза → BLOCKED.
4. RSS/DLP — `scripts/measure_rss_components.py` + `docs/verification/rss-components-measure-task29-ru.md` / `docs/design/rss-profile-windows-task29-ru.md`. Опциональные пороги alert: `JAZZ_ALERT_RSS_MB`, `JAZZ_ALERT_RSS_GROWTH_MB` (default growth **256** MiB в `live_alerts.py`). **Не** путать с WARN «лимит Windows (~260)» пути в `self_check.py` (MAX_PATH) и **не** с `path-size-v1` updater fingerprint.
5. Сбой: `failure_class` = `product_defect` | `environment` | `resource_limit` (или `null` при PASS/SKIPPED/BLOCKED без дефекта продукта).

---

## 2. Схема `acceptance-report.json` (ровно)

Идентична macOS-плану. **Никаких** дополнительных корневых полей.

```json
{
  "schema": "acceptance-report-v1",
  "platform": "windows",
  "base_ref": "main|<branch>",
  "commit": "<full sha>",
  "version": "0.1.38",
  "started_at": "<ISO-8601>",
  "finished_at": "<ISO-8601>",
  "cases": [
    {
      "id": "WIN-PORTABLE-01",
      "status": "PASS|FAIL|BLOCKED|SKIPPED",
      "failure_class": "product_defect|environment|resource_limit|null",
      "evidence": ["путь к артефакту"],
      "notes": ""
    }
  ]
}
```

Каталог прогона (пример):

```text
%USERPROFILE%\jazz-scribe-acceptance\windows-<YYYYMMDD-HHMM>\
  acceptance-report.json
  summary.md
  logs\
  artifacts\
```

В `notes`: OS/PS-версия, путь установки, метрики, `blocked_by_pr=…` — **не** отдельные JSON-поля схемы.

---

## 3. Протокол агента

1. Зафиксировать `commit`, `version`, `winver`, `$PSVersionTable.PSVersion` (целевой **5.1**), путь установки.
2. Идти по ID: P0 → P1 → P2. Один объект в `cases[]` на кейс.
3. Вердикт только по **PASS** / **FAIL** кейса; иначе **BLOCKED** / **SKIPPED**.
4. При FAIL — `failure_class`. При BLOCKED из-за PR — `notes` с `blocked_by_pr=#N`.
5. Обновить `acceptance-report.json` + `summary.md`. Без секретов.

---

## 4. Матрица кейсов

### P0

#### WIN-PORTABLE-01 — Распаковка portable zip без админа
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Portable zip стартует без UAC |
| **Предусловия** | Артефакт канала для `0.1.34`+; user-writable путь (не `Program Files`) |
| **Шаги** | Распаковать → из каталога: `jazz-scribe.cmd --version` (или `python -m jazz_scribe --version`) без UAC |
| **Ожидание** | Старт без Elevation; версия `0.1.34`+ |
| **PASS** | exit 0 **и** нет UAC prompt |
| **FAIL** | Нужен admin/UAC **или** launcher не стартует |
| **Артефакты** | `logs/WIN-PORTABLE-01.log` |
| **Требует PR** | `main` |

#### WIN-PORTABLE-02 — Кириллический путь установки
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Unicode-путь не ломает CLI |
| **Предусловия** | Каталог вида `…\Документы\ДжазСкрайб` |
| **Шаги** | `jazz-scribe.cmd doctor --no-network` или `--version` из кириллического пути |
| **Ожидание** | Нет `UnicodeEncodeError` / `ENOENT` из-за пути |
| **PASS** | exit 0; нет Unicode-traceback |
| **FAIL** | Traceback / не стартует из-за пути |
| **Артефакты** | `logs/WIN-PORTABLE-02.log` |
| **Требует PR** | `main` |

#### WIN-DLP-01 — RSS measure (компоненты / дерево)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Снять RSS idle / короткий сценарий через task29 measure |
| **Предусловия** | `scripts/measure_rss_components.py`; см. `docs/verification/rss-components-measure-task29-ru.md`. **Не** `path-size-v1`. **Не** путать с self-check WARN «лимит Windows (~260)» (MAX_PATH) |
| **Шаги** | `python scripts/measure_rss_components.py` (эквивалент из task29 docs); при live — смотреть `run_meta` `peak_rss_mb` / schema 2 tree fields |
| **Ожидание** | JSON measure; числа в MiB. Пороги: env `JAZZ_ALERT_RSS_MB` / `JAZZ_ALERT_RSS_GROWTH_MB` (default growth 256) если включены alerts — иначе зафиксировать метрики без выдуманного «260 MiB RSS» |
| **PASS** | Measure exit 0 **и** есть числовые RSS MiB в артефакте |
| **FAIL** | Traceback measure **или** hard alert сработал без `resource_limit`-notes |
| **Артефакты** | JSON → `artifacts/`; числа в `notes` |
| **Требует PR** | `main` |

#### WIN-PS51-01 — PowerShell 5.1 совместимость скриптов
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Скрипты не требуют синтаксиса PS7 |
| **Предусловия** | Windows PowerShell **5.1**; `scripts\measure-asr-latency-windows.cmd` |
| **Шаги** | `$PSVersionTable`; smoke `scripts\measure-asr-latency-windows.cmd` |
| **Ожидание** | Нет parser error PS7-only |
| **PASS** | Major=5 Minor=1 **и** нет SyntaxError |
| **FAIL** | SyntaxError / нужен только pwsh 7 |
| **Артефакты** | `logs/WIN-PS51-01.log` |
| **Требует PR** | `main` |

#### WIN-CA-01 — `--trust-system-ca` / корпоративный MITM
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | TLS через Windows CA store для bridge/Chromium |
| **Предусловия** | Флаг `live --trust-system-ca` (`cli.py`); MITM-стенд желателен |
| **Шаги** | `jazz-scribe.cmd live --trust-system-ca` (или mock+флаг на стенде); без записи токенов |
| **Ожидание** | Лог «TLS: trusting the Windows certificate store» / NODE_USE_SYSTEM_CA; handshake OK **или** BLOCKED без MITM |
| **PASS** | На MITM-стенде TLS OK с флагом |
| **FAIL** | На MITM-стенде handshake fails при корректном CA + флаге |
| **Артефакты** | `logs/WIN-CA-01.log` (без сертификатов/ключей) |
| **Требует PR** | `main` |

#### WIN-AW-01 — AudioWorklet capturer (`auto`)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Default `JAZZ_PCM_CAPTURER=auto` выбирает worklet при поддержке |
| **Предусловия** | Tip с #220; SaluteJazz live **или** `live --mock`; env unset или `auto` |
| **Шаги** | Короткий `live` / mock; проверить `logs\bridge-*.log` на capturer |
| **Ожидание** | PCM/`set_pcm_capture` в events; при worklet нет ложного unavailable |
| **PASS** | Есть PCM/events **и** режим worklet (или auto→worklet) при поддержке |
| **FAIL** | Нет PCM / crash при доступном worklet |
| **Артефакты** | `logs/WIN-AW-01.log` / фрагмент bridge log |
| **Требует PR** | `main` (#220) |

#### WIN-AW-02 — Fallback ScriptProcessor
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Forced scriptprocessor не роняет запись |
| **Предусловия** | `JAZZ_PCM_CAPTURER=scriptprocessor` (`bridge/src/sdk_session.mjs`) |
| **Шаги** | Установить env → короткий `live` / mock |
| **Ожидание** | Режим scriptprocessor; запись жива; WARN fallback допустим при auto |
| **PASS** | Режим scriptprocessor **и** нет crash |
| **FAIL** | Crash / нет записи |
| **Артефакты** | `logs/WIN-AW-02.log` |
| **Требует PR** | `main` (#220) |

#### WIN-WAV-01 — WAV recordings + PyAV decode path
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Live пишет WAV; selftest MP3→PCM через PyAV |
| **Предусловия** | (A) live/mock сессия **или** (B) `selftest --mp3-dir` с файлами `.mp3` (portable с пакетом `av`) |
| **Шаги** | A: после `live` проверить `meetings\<id>\recordings\*.wav`. B: `jazz-scribe.cmd selftest --mode offline --mp3-dir <dir> …` (см. `selftest/mp3_dir.py`) |
| **Ожидание** | WAV > 0 байт **или** MP3 успешно декодирован PyAV (без traceback «нет PyAV») |
| **PASS** | Хотя бы один путь (A или B) даёт ненулевой WAV/успешный decode |
| **FAIL** | Пустые recordings при живом PCM **или** PyAV/ffmpeg decode fail на валидном mp3 в portable |
| **Артефакты** | путь+size в `notes`; лог selftest |
| **Требует PR** | `main` |

#### WIN-LIVE-01 — Live SaluteJazz (`jazz-scribe live`)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Реальный join в комнату SaluteJazz 2–3 мин |
| **Предусловия** | `.env` с `JAZZ_SDK_KEY` и `JAZZ_ROOM_URL` **или** `JAZZ_ROOM_ID`+`JAZZ_ROOM_PASSWORD`; сеть до `salutejazz.ru`; **не** `--mock`. См. `docs/live-operator-runbook-ru.md` |
| **Шаги** | `jazz-scribe.cmd preflight` → `jazz-scribe.cmd live` (опц. `--room-url`); 2–3 мин; Ctrl+C; `meetings list` |
| **Ожидание** | Bridge+Chromium; бот в roster; `transcript.md` / `protocol.md` / `events.jsonl`. Нет ключа/комнаты → **BLOCKED** |
| **PASS** | Join+leave (Ctrl+C) без crash **и** есть `meetings\<id>\transcript.md` или `events.jsonl` > 0 |
| **FAIL** | Crash / невозможность leave при валидных env |
| **Артефакты** | пути meeting (без PII/аудио/ключей) |
| **Требует PR** | `main` |

#### WIN-LATENCY-01 — Harness `measure-asr-latency-windows`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Harness #217 даёт latency отчёт |
| **Предусловия** | `scripts\measure-asr-latency-windows.cmd` (+ `.ps1` / `measure_asr_latency_windows.py`); PS 5.1 |
| **Шаги** | Запуск cmd на короткий прогон |
| **Ожидание** | exit 0; числовые latency fields |
| **PASS** | exit 0 **и** есть latency metrics в артефакте |
| **FAIL** | Non-zero без documented причины / пустой отчёт |
| **Артефакты** | harness report → `artifacts/` |
| **Требует PR** | `main` (#217) |

#### WIN-UPD-01 — Updater канала
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | `scripts\update-jazz-scribe.cmd` check не ломает install |
| **Предусловия** | Скрипт updater; канал alpha/beta/stable; не форсировать prod. Fingerprint = `path-size-v1` (`scripts/runtime_fingerprint.py`), отдельно от RSS |
| **Шаги** | `scripts\update-jazz-scribe.cmd -DryRun` (как в runbook) или check канала |
| **Ожидание** | Check OK **или** BLOCKED офлайн |
| **PASS** | Check без порчи install **и** `--version` после OK |
| **FAIL** | Install повреждён |
| **Артефакты** | `logs/WIN-UPD-01.log` |
| **Требует PR** | `main` |

#### WIN-OLLAMA-01 — `llm` CLI / `ollama-status`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Подкоманды Ollama на tip (#215) |
| **Предусловия** | Tip с #215 |
| **Шаги** | `jazz-scribe.cmd llm -h`; `llm ollama-status` |
| **Ожидание** | Есть `ollama-install|serve|stop|status|pull` |
| **PASS** | Help содержит пять подкоманд **и** status без traceback |
| **FAIL** | Нет подкоманд / traceback |
| **Артефакты** | `logs/WIN-OLLAMA-01.log` |
| **Требует PR** | `main` (#215) |

#### WIN-OLLAMA-02 — `ollama-install` по манифесту (пин)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Install только с filled pin |
| **Предусловия** | `packaging/ollama.manifest.json`; **не** выдумывать sha256 |
| **Шаги** | Прочитать manifest; PLACEHOLDER/`pin_status=unfilled` → STOP. Иначе `llm ollama-install` |
| **Ожидание** | Сейчас pin PLACEHOLDER → **BLOCKED**. После pin: install без admin |
| **PASS** | (filled pin) install exit 0 **и** sha256 OK |
| **FAIL** | (filled pin) fail / hash mismatch / admin |
| **Артефакты** | `version`/`pin_status`/префикс sha256 в `notes` |
| **Требует PR** | `main` (блокер = **owner pin**) |

#### WIN-GIGACHAT-01 — `protocol --provider gigachat`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | GigaChat через protocol provider |
| **Предусловия** | Папка встречи с transcript; credentials → env `JAZZ_LLM_API_KEY`; нужен `--allow-cloud`. Нет credentials → BLOCKED |
| **Шаги** | `jazz-scribe.cmd protocol <meeting> --provider gigachat --allow-cloud` (секреты только env) |
| **Ожидание** | exit 0 **или** BLOCKED без ключа |
| **PASS** | exit 0 при валидных credentials |
| **FAIL** | Traceback при валидных credentials + allow-cloud |
| **Артефакты** | exit code в `notes` (без текста/токенов) |
| **Требует PR** | `main` (#215) |

#### WIN-SCRIBE-CMD-01 — `/scribe start|note|stop`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Chat-команды #223 |
| **Предусловия** | Live SaluteJazz; `JAZZ_SCRIBE_OPERATORS` = display name оператора; tip #223 |
| **Шаги** | В чате: `/scribe start` → `/scribe note тест` → `/scribe stop` затем `/scribe stop confirm` (или `leave confirm`); проверить `manual_notes.jsonl` |
| **Ожидание** | Ack; заметка в одну линию; leave по confirm |
| **PASS** | start+note записаны **и** `manual_notes.jsonl` существует |
| **FAIL** | Команды игнор при корректном operators / нет записи note |
| **Артефакты** | пути meeting artifacts (redacted) |
| **Требует PR** | `main` (#223) |

#### WIN-JEV-01 — Jev-гейт релизного артефакта
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Релизный артефакт с обязательным Jev acceptance |
| **Предусловия** | Workflow `jev-acceptance.yml` / check run; ключ `TYPESAFE_API_KEY` только в CI secrets |
| **Шаги** | Сверить Jev check для артефакта/SHA |
| **Ожидание** | Зелёный check **или** BLOCKED «нет gate / не релизный PR» |
| **PASS** | Успешный Jev check run для артефакта |
| **FAIL** | Jev красный на заявленном релизном артефакте |
| **Артефакты** | URL check run |
| **Требует PR** | `main` |

---

### P1

#### WIN-AW-03 — `JAZZ_PCM_CAPTURER=worklet` strict
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Strict worklet: fail-fast (сообщение в `pcm_worklet_core.mjs`) |
| **Предусловия** | Env `JAZZ_PCM_CAPTURER=worklet` |
| **Шаги** | Forced worklet; без AudioWorklet — явная ошибка |
| **Ожидание** | OK на support **или** явный fail-fast без silent fallback |
| **PASS** | Worklet OK **или** сообщение `AudioWorklet unavailable but JAZZ_PCM_CAPTURER=worklet requires it` |
| **FAIL** | Silent fallback на scriptprocessor при `worklet` |
| **Артефакты** | `logs/WIN-AW-03.log` |
| **Требует PR** | `main` (#220) |

#### WIN-LATENCY-02 — Сравнение latency capturer modes
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Сравнить harness при разных `JAZZ_PCM_CAPTURER` |
| **Предусловия** | WIN-LATENCY-01 возможен |
| **Шаги** | Прогоны при `scriptprocessor` и `auto`/`worklet` |
| **Ожидание** | Метрики записаны; порог регрессии — в `notes` владельца |
| **PASS** | Обе метрики есть **и** регрессия ≤ порога |
| **FAIL** | Регрессия > порога / harness падает |
| **Артефакты** | metrics в `notes` |
| **Требует PR** | `main` (#217) |

#### WIN-OLLAMA-03 — `ollama-serve` + `pull`
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Serve+pull после filled pin |
| **Предусловия** | WIN-OLLAMA-02 PASS; loopback `127.0.0.1:11434` |
| **Шаги** | `llm ollama-serve` → `llm pull` default_model → `ollama-status` |
| **Ожидание** | PLACEHOLDER → BLOCKED; иначе serve/pull OK |
| **PASS** | Serve up **и** model в status |
| **FAIL** | Fail при filled pin |
| **Артефакты** | status (без секретов) |
| **Требует PR** | `main` |

#### WIN-SCRIBE-CMD-02 — `/scribe note` нормализация
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | LF/CR → одна строка; без `---` injection |
| **Предусловия** | WIN-SCRIBE-CMD-01 |
| **Шаги** | `/scribe note` с LF/CR |
| **Ожидание** | Одна линия в `manual_notes.jsonl` |
| **PASS** | Одна линия **и** нет `---` injection |
| **FAIL** | Многострочность / injection |
| **Артефакты** | redacted sample в `notes` |
| **Требует PR** | `main` (#223) |

#### WIN-DASH-01 — `evals dashboard` CLI
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Подкоманда `evals dashboard` (`cli.py` → `selftest/evals_dashboard.py`) |
| **Предусловия** | tip `main` с #224 |
| **Шаги** | `jazz-scribe.cmd evals dashboard --help` |
| **Ожидание** | help exit 0; флаги `--evals-dir` / `--out-dir` / `--limit` |
| **PASS** | Help exit 0 с `--evals-dir`/`--out-dir`/`--limit` |
| **FAIL** | invalid choice / traceback |
| **Артефакты** | `logs/WIN-DASH-01.log` |
| **Требует PR** | `main` (#224) |

#### WIN-DASH-02 — history schema 2 в dashboard
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | HTML/MD из fixture schema 2 |
| **Предусловия** | tip `main`; JSONL schema 2: `tests/fixtures/evals_dashboard/runs.jsonl` → `<dir>/history/runs.jsonl` |
| **Шаги** | `jazz-scribe.cmd evals dashboard --evals-dir <dir> --out-dir <tmp> --limit 50` → `index.html` / `summary.md` |
| **Ожидание** | Артефакты без traceback |
| **PASS** | HTML и MD существуют **и** нет traceback |
| **FAIL** | Traceback / нет файлов |
| **Артефакты** | пути HTML/MD |
| **Требует PR** | `main` (#224) |

#### WIN-DLP-02 — Повторный join без утечки RSS
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | RSS после 2× live/leave не растёт сверх growth alert без объяснения |
| **Предусловия** | WIN-DLP-01; возможность 2× `live` (SaluteJazz или mock) |
| **Шаги** | 2× start/stop; снять RSS / `peak_rss_mb` |
| **Ожидание** | Рост в пределах `JAZZ_ALERT_RSS_GROWTH_MB` или явный `resource_limit` |
| **PASS** | Рост ≤ порога (числа в `notes`) |
| **FAIL** | Монотонный рост сверх порога без объяснения |
| **Артефакты** | measure / run_meta |
| **Требует PR** | `main` |

---

### P2

#### WIN-PORTABLE-03 — Путь с пробелами и скобками
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Quoting не ломает `jazz-scribe.cmd` |
| **Предусловия** | Путь вида `C:\jazz scribe (test)\app` |
| **Шаги** | `--version` из пути |
| **Ожидание** | exit 0 |
| **PASS** | exit 0 |
| **FAIL** | Ошибка quoting |
| **Артефакты** | лог |
| **Требует PR** | `main` |

#### WIN-CA-02 — Офлайн отказ TLS понятен
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Понятная ошибка без сети; нет zombie |
| **Предусловия** | Можно отключить сеть |
| **Шаги** | `live` без сети (без `--mock` если нужен TLS к серверу) |
| **Ожидание** | Понятное сообщение; процесс завершается |
| **PASS** | Понятная ошибка **и** не zombie |
| **FAIL** | Hang/zombie |
| **Артефакты** | лог (без секретов) |
| **Требует PR** | `main` |

#### WIN-UPD-02 — Abort update не корраптит install
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Прерванный download не ломает версию |
| **Предусловия** | Updater допускает interrupt |
| **Шаги** | Начать update → прервать → `--version` |
| **Ожидание** | Предыдущая версия запускается |
| **PASS** | `--version` exit 0 |
| **FAIL** | Install повреждён |
| **Артефакты** | лог |
| **Требует PR** | `main` |

#### WIN-OLLAMA-04 — Чужой listen на 11434 не kill
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | `ollama-stop` не убивает чужой процесс (`ollama_runtime.py`) |
| **Предусловия** | Чужой listen на `127.0.0.1:11434` **или** BLOCKED |
| **Шаги** | Чужой listen → `llm ollama-stop` → проверить что чужой жив |
| **Ожидание** | Сообщение «не убиваем чужой процесс» / stop пропущен |
| **PASS** | Чужой listen жив после stop |
| **FAIL** | Чужой процесс убит |
| **Артефакты** | статус порта в `notes` |
| **Требует PR** | `main` (#215) |

#### WIN-JEV-02 — Красный Jev не маскировать
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Красный gate сохранить evidence |
| **Предусловия** | Известный красный Jev **или** SKIPPED |
| **Шаги** | Зафиксировать URL/лог |
| **Ожидание** | FAIL/BLOCKED со ссылкой; не ложный PASS |
| **PASS** | Evidence сохранён; не объявлен PASS |
| **FAIL** | Красный gate скрыт / объявлен PASS |
| **Артефакты** | URL check run |
| **Требует PR** | `main` |

---

## 5. Покрытие чеклиста

| Тема | Кейсы |
|------|-------|
| Portable | WIN-PORTABLE-01..03 |
| DLP / RAM | WIN-DLP-01..02 (alerts; **не** «260 MiB» path-WARN) |
| Кириллица | WIN-PORTABLE-02 |
| PowerShell 5.1 | WIN-PS51-01 |
| trust-system-ca | WIN-CA-01..02 |
| AudioWorklet | WIN-AW-01..03 |
| WAV / PyAV | WIN-WAV-01 |
| Live SaluteJazz | WIN-LIVE-01 |
| Latency / #217 | WIN-LATENCY-01..02 |
| Updater | WIN-UPD-01..02 |
| Ollama | WIN-OLLAMA-01..04 |
| GigaChat | WIN-GIGACHAT-01 |
| `/scribe` | WIN-SCRIBE-CMD-01..02 |
| Jev | WIN-JEV-01..02 |
| Evals dashboard | WIN-DASH-01..02 (`main` / #224) |

## 6. Сводка счётчиков

| Приоритет | Всего | На tip `main` | Требует открытый PR |
|-----------|------:|--------------:|--------------------:|
| P0 | 16 | 16 | 0 |
| P1 | 7 | 7 | 0 |
| P2 | 5 | 5 | 0 |
| **Итого** | **28** | **28** | **0** |

## 7. Честность

- План **не** прогонялся на живом Windows / PS 5.1 в облаке.
- Нет SaluteJazz комнаты / `JAZZ_SDK_KEY` → WIN-LIVE-\* = **BLOCKED**. **Не** прикладывать аудио/видео встреч.
- Placeholder Ollama pin → install/serve/pull = **BLOCKED**.
- Dashboard (#224) на tip → WIN-DASH-\* runnable на `main`.
- Секреты (`JAZZ_SDK_KEY`, …) — никогда в JSON/логах/скриншотах.
