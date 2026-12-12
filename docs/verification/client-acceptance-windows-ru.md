# План клиентской приёмки — Windows

Документ для **владельца** и **локального ИИ-агента** на **Windows 10/11**.  
Оболочка целевая: **Windows PowerShell 5.1** (не только pwsh 7). Без Elevation / admin для portable-сценариев.

Параллельный macOS-план: `docs/verification/client-acceptance-macos-ru.md` — **та же** схема `acceptance-report.json`. В этом файле macOS не править.

**Честно:** этот план **написан в облачном агенте без живого Windows и без прогона на PowerShell 5.1**. Кейсы и команды сверены с tip `main`; PASS/FAIL на ноутбуке заказчика заполняет только локальный агент/владелец. Не прикладывать аудио/видео реальных встреч и не писать секреты в отчёт.

---

## 0. База: что на `main`, что требует открытых PR

| Ref | Commit | Версия |
|-----|--------|--------|
| `origin/main` | `c3e8e9c08faf1647d6cae78b933d2e4dff1a0d0d` | **0.1.33** |

### Уже в `main` (колонка «Требует PR» = `main` / «—»)

| PR | Что даёт |
|----|----------|
| [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) (`4b567ca`) | Portable Ollama CLI + GigaChat path; **пин zip PLACEHOLDER** → install/serve/pull = BLOCKED до owner pin |
| [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) (`8e76710`) | Windows ASR latency harness |
| [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) (`80a0a3f`) | AudioWorklet + ScriptProcessor fallback (`JAZZ_PCM_CAPTURER`) |
| [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) (`c3e8e9c`) | `/scribe start\|stop\|note` + manual notes |

### Ещё **не** в `main`

| PR | Состояние | Зачем |
|----|-----------|-------|
| [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) | **open** | `evals dashboard` MVP → WIN-DASH-\* |

Черновики [#216](https://github.com/ca11mebaraka/jazz-scribe/pull/216) / [#219](https://github.com/ca11mebaraka/jazz-scribe/pull/219) **не** закрывать и **не** требовать для приёмки. Issue #61 не закрывать агентом.

Перед прогоном: `gh pr view 224 --json state,mergedAt` — если влит, снять «Требует PR» у WIN-DASH-\*.

**Правило «Требует PR»:** `main` / «—» → код на tip; `#224` → при отсутствии команды ставить **BLOCKED** (не FAIL), в `notes` указать `blocked_by_pr=224`.

---

## 1. Жёсткие правила

1. **Синтетика / fixtures** сами по себе **не** дают customer PASS для live-кейсов. Live Zoom/Telemost — только на стенде владельца; **не** прикладывать записи встреч в evidence.
2. Секреты (Zoom SDK, GigaChat, токены) — **никогда** в `acceptance-report.json`, логах, скриншотах, issue/PR.
3. **BLOCKED ≠ FAIL.** Нет конференции / MITM-стенда / credentials / owner pin Ollama / PR #224 / артефакта релиза → BLOCKED.
4. Пороги RSS/DLP — `docs/design/rss-profile-windows-task29-ru.md`, `docs/verification/rss-components-measure-task29-ru.md` (**не** `path-size-v1` / `runtime_fingerprint` — это updater).
5. Сбой классифицировать: `product_defect` | `environment` | `resource_limit` (или `null` при PASS/SKIPPED/BLOCKED без дефекта продукта).

---

## 2. Схема `acceptance-report.json` (ровно)

Идентична macOS-плану. **Никаких** дополнительных корневых полей (`git_sha`, `environment`, `summary`, …) и лишних полей в `cases[]`.

```json
{
  "schema": "acceptance-report-v1",
  "platform": "windows",
  "base_ref": "main|<branch>",
  "commit": "<full sha>",
  "version": "0.1.33",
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

В `notes` можно кратко указать OS/PS-версию, путь установки, метрики (RSS MiB, latency ms), `blocked_by_pr=…` — **не** выносить их в отдельные JSON-поля схемы.

---

## 3. Протокол агента

1. Зафиксировать `commit` (= tip или SHA артефакта), `version`, `winver` / `[Environment]::OSVersion`, `$PSVersionTable.PSVersion` (целевой **5.1**), путь установки (кириллица — в `notes`).
2. Идти по матрице **по ID**; P0 → P1 → P2. Один объект в `cases[]` на кейс.
3. Однозначный вердикт по **PASS** / **FAIL** кейса; иначе **BLOCKED** / **SKIPPED**.
4. При FAIL — заполнить `failure_class`. При BLOCKED из-за PR — `notes` с `blocked_by_pr=#N`.
5. Обновить `acceptance-report.json` + краткий `summary.md` (таблица ID → status). Без секретов.

---

## 4. Матрица кейсов

Легенда **Требует PR**: `main` / «—» = tip `c3e8e9c`+; `#224` = dashboard.

### P0

#### WIN-PORTABLE-01 — Распаковка portable zip без админа
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Portable zip стартует без UAC |
| **Предусловия** | Артефакт канала (alpha/beta/stable) для `0.1.33`+; права пользователя без Elevation |
| **Шаги** | Распаковать в `%USERPROFILE%\jazz-scribe` (или иной user-writable путь) → launcher/`--version` без UAC |
| **Ожидание** | Старт без запроса Elevation; версия совпадает с манифестом релиза |
| **PASS** | exit 0 у `--version`/launcher **и** нет UAC prompt |
| **FAIL** | Нужен admin/UAC **или** launcher не стартует / версия не совпадает |
| **Артефакты** | `logs/WIN-PORTABLE-01.log`; путь установки в `notes` |
| **Требует PR** | `main` |

#### WIN-PORTABLE-02 — Кириллический путь установки
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Unicode-путь не ломает CLI/bridge |
| **Предусловия** | WIN-PORTABLE-01 или эквивалентный zip; каталог вида `…\Документы\ДжазСкрайб` |
| **Шаги** | Распаковать/запустить из кириллического пути; короткий CLI smoke; при возможности — создать файл сессии |
| **Ожидание** | Нет `ENOENT` / `UnicodeEncodeError`; файлы создаются |
| **PASS** | CLI exit 0 из кириллического пути; нет Unicode-traceback в логе |
| **FAIL** | Traceback / невозможность создать файл из-за пути |
| **Артефакты** | `logs/WIN-PORTABLE-02.log` (пути без секретов) |
| **Требует PR** | `main` |

#### WIN-DLP-01 — RSS / рабочий набор vs budget (~260 MiB WARN)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | RSS idle + короткий join в бюджете WARN≈260 MiB |
| **Предусловия** | Portable install; `scripts/measure_rss_components.py` (см. `docs/verification/rss-components-measure-task29-ru.md`); **не** путать с `path-size-v1` |
| **Шаги** | `python scripts/measure_rss_components.py` (или эквивалент из task29 docs) на idle + короткий join; сравнить с порогом из `docs/design/rss-profile-windows-task29-ru.md` / release notes |
| **Ожидание** | JSON measure; idle/join не превышают hard-fail без объяснения; WARN допустим как метрика, если политика канала так говорит |
| **PASS** | Measure exit 0 **и** RSS ≤ hard-fail бюджета (WARN-only не автоматический FAIL) |
| **FAIL** | Hard-fail превышен без `resource_limit`-обоснования **или** measure падает traceback |
| **Артефакты** | JSON measure → `artifacts/`; RSS числа в `notes` |
| **Требует PR** | `main` |

#### WIN-PS51-01 — PowerShell 5.1 совместимость скриптов
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Скрипты не требуют синтаксиса PS7 |
| **Предусловия** | Windows PowerShell **5.1** (`$PSVersionTable.PSVersion`); файлы `scripts\measure-asr-latency-windows.cmd` / `.ps1` на tip |
| **Шаги** | В PS 5.1: `$PSVersionTable`; smoke `scripts\measure-asr-latency-windows.cmd` (или documented `.ps1`) |
| **Ожидание** | Нет ошибки парсера PS7-only; smoke exit 0 (или документированный non-zero без SyntaxError) |
| **PASS** | Major=5, Minor=1 **и** нет parser/syntax error |
| **FAIL** | SyntaxError / требуется pwsh 7 для базового скрипта |
| **Артефакты** | `logs/WIN-PS51-01.log` с `$PSVersionTable` |
| **Требует PR** | `main` |

#### WIN-CA-01 — `--trust-system-ca` / корпоративный MITM
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | TLS через system CA в MITM-среде |
| **Предусловия** | CLI с `--trust-system-ca` (`docs/cli-options-ru.md`); желателен MITM/прокси-стенд |
| **Шаги** | Запуск с `--trust-system-ca`; HTTPS к нужному endpoint **без** записи токенов |
| **Ожидание** | Handshake OK **или** нет стенда → BLOCKED |
| **PASS** | TLS OK при включённом флаге на MITM-стенде |
| **FAIL** | На MITM-стенде handshake fails при корректном system CA / флаге |
| **Артефакты** | `logs/WIN-CA-01.log` (без сертификатов/токенов) |
| **Требует PR** | `main` |

#### WIN-AW-01 — AudioWorklet capturer (`auto`)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Default capturer выбирает worklet при поддержке |
| **Предусловия** | Tip с #220; live или bridge-стенд; `JAZZ_PCM_CAPTURER=auto` (default) |
| **Шаги** | Join/короткая сессия; проверить лог capturer |
| **Ожидание** | PCM пишется; при наличии worklet нет ложного «AudioWorklet unavailable» |
| **PASS** | Сессия пишет PCM **и** режим capturer = worklet (или auto→worklet) при поддержке |
| **FAIL** | Нет PCM / crash при доступном worklet |
| **Артефакты** | фрагмент лога capturer в `logs/WIN-AW-01.log` |
| **Требует PR** | `main` (#220) |

#### WIN-AW-02 — Fallback ScriptProcessor
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Явный fallback не роняет запись |
| **Предусловия** | Tip с #220; можно выставить `JAZZ_PCM_CAPTURER=scriptprocessor` |
| **Шаги** | `JAZZ_PCM_CAPTURER=scriptprocessor` → короткий join |
| **Ожидание** | Fallback/режим scriptprocessor; запись жива; WARN в логе допустим |
| **PASS** | Режим scriptprocessor **и** PCM/сессия без crash |
| **FAIL** | Crash / нет записи при forced scriptprocessor |
| **Артефакты** | `logs/WIN-AW-02.log` |
| **Требует PR** | `main` (#220) |

#### WIN-MP3-01 — MP3 / PyAV путь записи
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Сессия даёт ненулевой медиафайл |
| **Предусловия** | Рабочий install; сценарий записи по user-guide |
| **Шаги** | Завершить сессию → проверить MP3/контейнер на диске |
| **Ожидание** | Файл > 0 байт; открывается; нет PyAV traceback |
| **PASS** | `length(file) > 0` **и** нет PyAV traceback в логе |
| **FAIL** | Пустой/отсутствующий файл **или** PyAV traceback |
| **Артефакты** | путь+size в `notes`; `logs/WIN-MP3-01.log` |
| **Требует PR** | `main` |

#### WIN-LIVE-01 — Live Zoom/Telemost (#59 context)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Живой join 2–3 мин |
| **Предусловия** | Аккаунт/SDK credentials владельца; **не** synthetic-only; согласие на live |
| **Шаги** | Реальный join → 2–3 мин речи → stop; проверить protocol/transcript пути |
| **Ожидание** | Join/leave стабильны; артефакты на диске. Нет аккаунта → BLOCKED |
| **PASS** | Join+leave без crash **и** есть protocol/transcript файл(ы) |
| **FAIL** | Crash / невозможность leave при валидных credentials |
| **Артефакты** | пути (без PII/аудио) в `evidence`; **не** прикладывать записи встреч |
| **Требует PR** | `main` |

#### WIN-LATENCY-01 — Harness `measure-asr-latency-windows`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Harness #217 даёт latency JSON/лог |
| **Предусловия** | Tip с #217; PS 5.1; `scripts\measure-asr-latency-windows.cmd` |
| **Шаги** | Запуск cmd/ps1 на короткий прогон |
| **Ожидание** | exit 0; метрики latency в отчёте |
| **PASS** | exit 0 **и** в артефакте есть числовые latency fields |
| **FAIL** | Non-zero без documented причины **или** пустой отчёт |
| **Артефакты** | путь harness report → `artifacts/` |
| **Требует PR** | `main` (#217) |

#### WIN-UPD-01 — Updater канала
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Update check канала не ломает install |
| **Предусловия** | `scripts\update-jazz-scribe.cmd` (или `.ps1`); канал alpha/beta/stable; **не** форсировать prod без согласия. Fingerprint updater = `path-size-v1` (`scripts/runtime_fingerprint.*`), отдельно от RSS |
| **Шаги** | Check текущего канала; при офлайне — зафиксировать |
| **Ожидание** | Check отрабатывает **или** BLOCKED «нет update server / офлайн» |
| **PASS** | Check завершился без порчи install **и** `--version` после check OK |
| **FAIL** | Install повреждён / launcher не стартует после check |
| **Артефакты** | `logs/WIN-UPD-01.log` (без URL с токенами) |
| **Требует PR** | `main` |

#### WIN-OLLAMA-01 — `llm` CLI / `ollama-status` на tip
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Подкоманды Ollama видны на tip (#215) |
| **Предусловия** | Tip `main` с #215; `PYTHONPATH=src` или portable CLI |
| **Шаги** | `python -m jazz_scribe llm -h`; `llm ollama-status` |
| **Ожидание** | В help есть `ollama-install|serve|stop|status|pull`; status не traceback (serve может быть down) |
| **PASS** | Help содержит все пять подкоманд **и** `ollama-status` exit 0 (или документированный «not running») |
| **FAIL** | Нет подкоманд **или** traceback |
| **Артефакты** | `logs/WIN-OLLAMA-01.log` |
| **Требует PR** | `main` (#215) |

#### WIN-OLLAMA-02 — `ollama-install` по манифесту (пин)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Install только с filled pin; иначе BLOCKED |
| **Предусловия** | Файл `packaging/ollama.manifest.json`; **не** выдумывать sha256 |
| **Шаги** | Прочитать manifest; если `pin_status=unfilled` / PLACEHOLDER → STOP. Иначе `llm ollama-install` |
| **Ожидание** | На момент плана pin PLACEHOLDER → **BLOCKED**. После pin: install без admin, sha256 OK |
| **PASS** | (только при filled pin) install exit 0 **и** sha256 совпал |
| **FAIL** | (при filled pin) install failed / hash mismatch / потребовался admin |
| **Артефакты** | поля manifest (`version`,`pin_status`, префикс sha256) в `notes` — без бинарников |
| **Требует PR** | `main` (блокер = **owner pin**, не PR) |

#### WIN-GIGACHAT-01 — GigaChat через protocol `--provider`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Provider path GigaChat отрабатывает |
| **Предусловия** | Tip с #215; credentials владельца **или** явное отсутствие → BLOCKED |
| **Шаги** | Protocol/`--provider` GigaChat по user-guide (секреты только в env) |
| **Ожидание** | Успешный ответ **или** BLOCKED «нет credentials» |
| **PASS** | exit 0 при валидных credentials |
| **FAIL** | Traceback / non-zero при валидных credentials |
| **Артефакты** | exit code + длина ответа в `notes` (**без** текста/токенов) |
| **Требует PR** | `main` (#215) |

#### WIN-SCRIBE-CMD-01 — `/scribe start|stop|note`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Chat-команды #223 пишут manual notes |
| **Предусловия** | Tip с #223; чат конференции или documented dry path |
| **Шаги** | `/scribe start` → `/scribe note тест` → `/scribe stop`; проверить `manual_notes.jsonl` / protocol |
| **Ожидание** | Ack; заметка в одну линию; нет markdown-injection |
| **PASS** | Все три команды ack **и** есть запись в `manual_notes.jsonl`/protocol |
| **FAIL** | Команда не ack / нет записи / injection заголовков |
| **Артефакты** | пути артефактов (redacted) |
| **Требует PR** | `main` (#223) |

#### WIN-JEV-01 — Jev-гейт релизного артефакта
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Используемый артефакт прошёл обязательный Jev gate |
| **Предусловия** | Релизный/CI артефакт с историей #210; доступ к check run или локальному jev |
| **Шаги** | Сверить Jev check для артефакта; при отсутствии gate → BLOCKED |
| **Ожидание** | Gate зелёный **или** BLOCKED «артефакт без gate» |
| **PASS** | Есть успешный Jev check run для данного артефакта/SHA |
| **FAIL** | Jev красный при заявленном релизном артефакте |
| **Артефакты** | URL check run в `evidence` |
| **Требует PR** | `main` |

---

### P1

#### WIN-AW-03 — `JAZZ_PCM_CAPTURER=worklet` strict
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Strict worklet: fail-fast без silent fallback |
| **Предусловия** | Tip #220; возможность выставить `JAZZ_PCM_CAPTURER=worklet` |
| **Шаги** | Forced worklet; на среде без AudioWorklet ожидать явную ошибку |
| **Ожидание** | При поддержке — PASS; без support — явная ошибка (не silent scriptprocessor) |
| **PASS** | Worklet OK **или** явный fail-fast message без silent fallback |
| **FAIL** | Silent fallback при `worklet` **или** непонятный crash |
| **Артефакты** | `logs/WIN-AW-03.log` |
| **Требует PR** | `main` (#220) |

#### WIN-LATENCY-02 — Сравнение latency capturer modes
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | p50/p95 scriptprocessor vs auto/worklet |
| **Предусловия** | WIN-LATENCY-01 возможен; два режима capturer |
| **Шаги** | Harness при `scriptprocessor` и `auto`/`worklet`; сравнить |
| **Ожидание** | Метрики записаны; регрессия > порога владельца → FAIL |
| **PASS** | Обе метрики записаны **и** регрессия ≤ порога (порог в `notes`) |
| **FAIL** | Регрессия > порога **или** harness падает в одном из режимов |
| **Артефакты** | таблица metrics в `notes` / `artifacts/` |
| **Требует PR** | `main` (#217) |

#### WIN-OLLAMA-03 — `ollama-serve` + `pull`
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Serve+pull после filled pin |
| **Предусловия** | WIN-OLLAMA-02 PASS (filled pin); сеть; loopback |
| **Шаги** | `ollama-serve` на `127.0.0.1:11434` → `pull` `default_model` → `ollama-status` |
| **Ожидание** | Пока PLACEHOLDER → **BLOCKED**. После pin: serve/pull OK |
| **PASS** | Serve up **и** model в status после pull |
| **FAIL** | Serve/pull fail при filled pin |
| **Артефакты** | status вывод (без секретов); PID в `notes` |
| **Требует PR** | `main` |

#### WIN-SCRIBE-CMD-02 — `/scribe note` нормализация пробелов
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | LF/CR → одна строка; без `---` injection |
| **Предусловия** | WIN-SCRIBE-CMD-01 возможен |
| **Шаги** | `/scribe note` с LF/CR в тексте |
| **Ожидание** | Одна строка в `manual_notes.jsonl`; protocol без injection |
| **PASS** | Ровно одна линия заметки **и** нет `---` injection |
| **FAIL** | Многострочная запись / injection заголовков |
| **Артефакты** | redacted sample-строка в `notes` |
| **Требует PR** | `main` (#223) |

#### WIN-DASH-01 — `evals dashboard` CLI
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Подкоманда `evals dashboard` |
| **Предусловия** | До merge #224 на tip команды нет → BLOCKED. После merge / checkout ветки PR — CLI доступен |
| **Шаги** | `python -m jazz_scribe evals dashboard --help` |
| **Ожидание** | До merge: invalid choice → BLOCKED (`notes`: `blocked_by_pr=224`). После: help exit 0 |
| **PASS** | Help exit 0 **и** видны `--evals-dir`/`--out-dir` |
| **FAIL** | После появления команды — traceback / help отсутствует |
| **Артефакты** | `logs/WIN-DASH-01.log` |
| **Требует PR** | **#224** |

#### WIN-DASH-02 — history schema 2 в dashboard
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Dashboard строит HTML/MD из fixture schema 2 |
| **Предусловия** | #224 влит или checkout ветки; fixture `tests/fixtures/evals_dashboard/` / example |
| **Шаги** | `evals dashboard` на fixture → проверить `index.html` / `summary.md` |
| **Ожидание** | Артефакты без traceback; schema 2 fields отражены. Без #224 → BLOCKED |
| **PASS** | HTML и MD существуют **и** нет traceback |
| **FAIL** | Traceback / пустой вывод при наличии #224 |
| **Артефакты** | пути HTML/MD |
| **Требует PR** | **#224** |

#### WIN-DLP-02 — Повторный join без утечки RSS
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Нет монотонного роста RSS после 2× join/leave |
| **Предусловия** | WIN-DLP-01 measure доступен; возможность 2× join/leave |
| **Шаги** | join/leave ×2; снять RSS после второго leave |
| **Ожидание** | Рост в пределах бюджета / GC-объяснения |
| **PASS** | RSS после 2-го leave ≤ бюджета (числа в `notes`) |
| **FAIL** | Монотонный рост сверх hard-fail без объяснения |
| **Артефакты** | measure JSON до/после |
| **Требует PR** | `main` |

---

### P2

#### WIN-PORTABLE-03 — Путь с пробелами и скобками
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Quoting cmd/PS не ломает launcher |
| **Предусловия** | Zip; путь вида `C:\jazz scribe (test)\app` |
| **Шаги** | Распаковать/запустить `--version` из пути с пробелами/скобками |
| **Ожидание** | exit 0 |
| **PASS** | `--version` exit 0 |
| **FAIL** | Ошибка quoting / не стартует |
| **Артефакты** | `logs/WIN-PORTABLE-03.log` |
| **Требует PR** | `main` |

#### WIN-CA-02 — Офлайн отказ TLS понятен
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Понятная ошибка без сети; нет zombie |
| **Предусловия** | Возможность отключить сеть / блокировать DNS |
| **Шаги** | Запрос к API без сети |
| **Ожидание** | Понятное сообщение; процесс завершается |
| **PASS** | Есть понятная ошибка **и** процесс не остаётся zombie |
| **FAIL** | Hang/zombie **или** traceback без user-facing текста |
| **Артефакты** | текст ошибки (без секретов) в логе |
| **Требует PR** | `main` |

#### WIN-UPD-02 — Abort update не корраптит install
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Прерванный download не ломает предыдущую версию |
| **Предусловия** | Updater допускает interrupt; WIN-UPD-01 возможен |
| **Шаги** | Начать update → прервать download → `--version` |
| **Ожидание** | Предыдущая версия запускается |
| **PASS** | `--version` exit 0 после abort |
| **FAIL** | Install повреждён / не запускается |
| **Артефакты** | `logs/WIN-UPD-02.log` |
| **Требует PR** | `main` |

#### WIN-OLLAMA-04 — Чужой listen на 11434 не kill
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | `ollama-stop` не убивает чужой процесс |
| **Предусловия** | Можно поднять чужой listen на `127.0.0.1:11434` **или** BLOCKED |
| **Шаги** | Чужой listen → `llm ollama-stop` → проверить что чужой жив |
| **Ожидание** | Чужой процесс жив; documented behavior |
| **PASS** | Чужой PID/listen жив после `ollama-stop` |
| **FAIL** | Чужой процесс убит |
| **Артефакты** | статус порта до/после в `notes` |
| **Требует PR** | `main` (#215) |

#### WIN-JEV-02 — Красный Jev не маскировать
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | При красном gate сохранить evidence, не «чинить» без владельца |
| **Предусловия** | Известный красный Jev check **или** SKIPPED если такого нет |
| **Шаги** | Зафиксировать URL/лог красного gate |
| **Ожидание** | Статус FAIL или BLOCKED с ссылкой; не скрывать |
| **PASS** | (информативно) evidence красного gate сохранён; не выдано ложного PASS |
| **FAIL** | Красный gate объявлен PASS / evidence уничтожен |
| **Артефакты** | URL check run |
| **Требует PR** | `main` |

---

## 5. Покрытие чеклиста

| Тема | Кейсы |
|------|-------|
| Portable | WIN-PORTABLE-01..03 |
| DLP / RAM / ~260 WARN | WIN-DLP-01..02 |
| Кириллица | WIN-PORTABLE-02 |
| PowerShell 5.1 | WIN-PS51-01 |
| trust-system-ca | WIN-CA-01..02 |
| AudioWorklet | WIN-AW-01..03 |
| MP3 / PyAV | WIN-MP3-01 |
| Live / #59 | WIN-LIVE-01 |
| Latency / #217 | WIN-LATENCY-01..02 |
| Updater | WIN-UPD-01..02 |
| Ollama | WIN-OLLAMA-01..04 (pin PLACEHOLDER → BLOCKED install/serve/pull) |
| GigaChat | WIN-GIGACHAT-01 |
| `/scribe` | WIN-SCRIBE-CMD-01..02 |
| Jev | WIN-JEV-01..02 |
| Evals dashboard | WIN-DASH-01..02 (**#224**) |

## 6. Сводка счётчиков

| Приоритет | Всего | На tip `main` | Требует #224 | Типичный BLOCKED без стенда/pin |
|-----------|------:|--------------:|-------------:|----------------------------------|
| P0 | 16 | 16 | 0 | OLLAMA-02 pin; LIVE/CA/GigaChat без стенда |
| P1 | 7 | 5 | 2 | OLLAMA-03; DASH-\* |
| P2 | 5 | 5 | 0 | OLLAMA-04 без чужого listen |
| **Итого** | **28** | **26** | **2** | |

## 7. Честность

- План **не** прогонялся на живом Windows / PS 5.1 в облаке.
- Нет Zoom/Telemost → WIN-LIVE-\* / связанные capturer = **BLOCKED**, не FAIL/PASS. **Не** прикладывать аудио/видео встреч.
- Placeholder Ollama pin → install/serve/pull = **BLOCKED**.
- Dashboard до merge #224 → **BLOCKED** (`notes`: `blocked_by_pr=224`).
- Секреты / токены / SDK keys — никогда в JSON/логах/скриншотах.
