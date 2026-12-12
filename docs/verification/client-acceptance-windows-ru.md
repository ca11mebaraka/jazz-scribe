# Приёмка клиента: Windows (план)

План приёмки на живом Windows-ноутбуке заказчика. **Синтетика / fixtures / `synthetic_mode=true` — не PASS.** Полный PASS только на живом Zoom/Telemost + реальном микрофоне/динамиках. Репозиторий: [ca11mebaraka/jazz-scribe](https://github.com/ca11mebaraka/jazz-scribe).

**Честно:** этот план **написан в облачном агенте без живого Windows и без прогона на PowerShell 5.1**. Кейсы и команды сверены с tip `main`; PASS/FAIL на ноутбуке заказчика заполняет только локальный агент/владелец. Не прикладывать аудио/видео реальных встреч и не писать секреты в отчёт.

macOS-план (отдельный агент): `docs/verification/client-acceptance-macos-ru.md` — в этом файле не править.

## База main

| Поле | Значение |
|------|----------|
| Tip `main` (на момент плана) | `c3e8e9c08faf1647d6cae78b933d2e4dff1a0d0d` |
| Short SHA | `c3e8e9c` |
| Версия пакета | `0.1.33` (`src/jazz_scribe/__version__.py`) |
| Как сверить tip | `git fetch origin main && git rev-parse origin/main` |
| Как сверить версию | `PYTHONPATH=src python -m jazz_scribe --version` или `from jazz_scribe import __version__` |

В отчёте агента обязательно: `git_sha` (= tip или SHA артефакта), `package_version`, `base_commit_expected=c3e8e9c08faf1647d6cae78b933d2e4dff1a0d0d`.

## Матрица открытых PR (на момент плана)

| PR | Тема | В `main`? | Влияние на Windows-кейсы |
|----|------|-----------|---------------------------|
| [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) | Portable Ollama + GigaChat path (#53) | **да** (`4b567ca`) | WIN-OLLAMA-\* / WIN-GIGACHAT-01 на tip; **пин zip всё ещё PLACEHOLDER** → install **BLOCKED** до owner pin |
| [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) | Windows ASR latency harness (#55/#33) | **да** (`8e76710`) | WIN-LATENCY-\* на tip |
| [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) | AudioWorklet + ScriptProcessor fallback (#56) | **да** (`80a0a3f`) | WIN-AW-\* на tip |
| [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) | `/scribe start\|stop\|note` + protocol notes (#36) | **да** (`c3e8e9c`) | WIN-SCRIBE-CMD-\* на tip |
| [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) | Evals dashboard + history schema 2 (#37) | **нет** (`open`, `mergeable_state=dirty`) | WIN-DASH-\* → **Требует PR #224** |

Черновики [#216](https://github.com/ca11mebaraka/jazz-scribe/pull/216) / [#219](https://github.com/ca11mebaraka/jazz-scribe/pull/219) **не** закрывать и **не** требовать для приёмки.

Перед прогоном: `gh pr view 224 --json state,mergedAt` — если влит, перенести WIN-DASH-\* в колонку tip и снять «Требует PR».

### Правило колонки «Требует PR»

- Пусто / «—» → кейс на tip `main` (`c3e8e9c` / новее).
- `Требует PR #N` → фича **ещё не** в tip; агент **не** ставит FAIL за отсутствие; статус **BLOCKED** с `blocked_by_pr=#N`, пока PR не влит (или явный checkout ветки PR по решению владельца).
- На момент плана **единственный** открытый gate: **#224**. #215/#217/#220/#223 — в tip.

## Протокол агента на Windows

1. Зафиксировать `git_sha`, `package_version`, hostname (без секретов), ОС (`winver` / `[Environment]::OSVersion`), PowerShell (`$PSVersionTable.PSVersion` — целевой **5.1**), путь установки (в т.ч. кириллица).
2. Для каждого кейса: один JSON-объект в `cases[]` (схема ниже). Статусы: `PASS` | `FAIL` | `BLOCKED` | `SKIP`.
3. **BLOCKED ≠ FAIL.** Причины BLOCKED: нет живой конференции / нет сети / нет GPU / нет owner pin Ollama / «Требует PR» / нет артефакта релиза / нет credentials (без записи секретов).
4. Синтетика: `environment.synthetic_mode=true` → итоговый `summary` **не** `PASS`; в `notes` — «synthetic-only, not customer PASS».
5. Секреты (Zoom SDK, GigaChat, токены) — **никогда** в JSON, логах, скриншотах, `evidence_paths`.
6. Пороги: RSS / DLP — по `docs/design/rss-profile-windows-task29-ru.md`, `docs/verification/rss-components-measure-task29-ru.md` и release notes канала (**не** путать с отпечатком updater `path-size-v1`); latency — сравнение с прежним ScriptProcessor / harness; Ollama — только после заполненного `packaging/ollama.manifest.json`.
7. Итоговый файл: `acceptance-report-windows-v1.json` (+ опционально `.md` summary). Схема — общая с macOS-агентом (`schema=acceptance-report-v1`).

## Общая схема отчёта `acceptance-report-v1`

```json
{
  "schema": "acceptance-report-v1",
  "platform": "windows",
  "git_sha": "c3e8e9c08faf1647d6cae78b933d2e4dff1a0d0d",
  "package_version": "0.1.33",
  "base_commit_expected": "c3e8e9c08faf1647d6cae78b933d2e4dff1a0d0d",
  "agent": { "name": "string", "started_at": "ISO-8601", "finished_at": "ISO-8601" },
  "environment": {
    "os": "Windows 10/11 …",
    "powershell": "5.1.x",
    "install_path": "string",
    "path_has_cyrillic": true,
    "synthetic_mode": false,
    "gpu": "string|null",
    "ram_gib": 0
  },
  "cases": [
    {
      "id": "WIN-PORTABLE-01",
      "priority": "P0",
      "title": "string",
      "requires_pr": null,
      "status": "PASS",
      "blocked_by_pr": null,
      "evidence_paths": [],
      "metrics": {},
      "notes": "string"
    }
  ],
  "summary": {
    "pass": 0,
    "fail": 0,
    "blocked": 0,
    "skip": 0,
    "result": "PASS|FAIL|BLOCKED|INCOMPLETE"
  }
}
```

- `requires_pr`: `null` или номер PR (например `224`).
- `blocked_by_pr`: заполнять при `status=BLOCKED` из-за незакрытого PR.
- `metrics`: числовые поля (RSS MiB, latency ms, exit codes) без PII.
- macOS-агент использует ту же `schema` и `cases[]`, `platform=macos`.

---

## Кейсы P0

### WIN-PORTABLE-01 — Распаковка portable zip без админа
- **Шаги:** скачать артефакт канала (alpha/beta/stable) → распаковать в `%USERPROFILE%\jazz-scribe` или путь с кириллицей → запуск без UAC.
- **Ожидание:** бинарь/launcher стартует; нет запроса Elevation; `package_version` совпадает с манифестом релиза.
- **Доказательства:** скрин первого экрана / лог `--version`; путь установки в `environment.install_path`.
- **Требует PR:** —

### WIN-PORTABLE-02 — Кириллический путь установки
- **Шаги:** установить/распаковать в каталог вида `C:\Users\<user>\Документы\ДжазСкрайб`.
- **Ожидание:** CLI и bridge стартуют; запись сессии создаёт файлы без `ENOENT`/`UnicodeEncodeError`.
- **Доказательства:** пути в логе (без секретов); `path_has_cyrillic=true`.
- **Требует PR:** —

### WIN-DLP-01 — RSS / рабочий набор vs budget (~260 MiB WARN)
- **Шаги:** `python scripts/measure_rss_components.py` (или эквивалент из `docs/verification/rss-components-measure-task29-ru.md`); сценарий idle + короткий live join; сравнить с порогом WARN ≈ 260 MiB (`docs/design/rss-profile-windows-task29-ru.md` / release notes). **Не** использовать `path-size-v1` / `runtime_fingerprint` — это контракт updater, не RSS.
- **Ожидание:** idle и короткий join не превышают hard-fail бюджета без объяснения; WARN фиксируется как метрика, не как автоматический FAIL, если в политике канала WARN допустим.
- **Доказательства:** `metrics.rss_mib_idle`, `metrics.rss_mib_join`, путь JSON measure.
- **Требует PR:** —

### WIN-PS51-01 — PowerShell 5.1 совместимость скриптов
- **Шаги:** на машине с Windows PowerShell **5.1** (не только pwsh 7): `scripts\measure-asr-latency-windows.cmd` / documented `.ps1` из packaging; `Get-Host`.
- **Ожидание:** скрипты не требуют синтаксиса PS7; exit 0 на smoke; ошибка парсера = FAIL.
- **Доказательства:** вывод `$PSVersionTable`; exit code.
- **Требует PR:** —

### WIN-CA-01 — trust-system-ca / корпоративный MITM
- **Шаги:** CLI/launcher с флагом `--trust-system-ca` (см. `docs/cli-options-ru.md`); HTTPS к нужным endpoints (без утечки токенов).
- **Ожидание:** TLS handshake успешен в среде с корпоративным прокси/MITM **или** явный BLOCKED «нет MITM-стенда» (не FAIL).
- **Доказательства:** краткий лог TLS OK / код ошибки без сертификатов в base64.
- **Требует PR:** —

### WIN-AW-01 — AudioWorklet capturer (auto)
- **Шаги:** live join; `JAZZ_PCM_CAPTURER=auto` (default); убедиться что worklet путь выбран при поддержке браузерного runtime.
- **Ожидание:** PCM идёт; в логе нет принудительного «AudioWorklet unavailable» при наличии worklet; сессия пишет аудио.
- **Доказательства:** фрагмент лога capturer; длина PCM/сессии.
- **Требует PR:** — (#220 в tip `80a0a3f`)

### WIN-AW-02 — Fallback ScriptProcessor
- **Шаги:** `JAZZ_PCM_CAPTURER=scriptprocessor` **или** среда без worklet; короткий join.
- **Ожидание:** явный fallback; запись не падает; предупреждение в логе допустимо.
- **Доказательства:** лог fallback; метка capturer mode.
- **Требует PR:** — (#220 в tip)

### WIN-MP3-01 — MP3 / PyAV путь записи
- **Шаги:** завершить сессию с ожидаемым MP3/контейнером по user-guide; проверить файл на диске.
- **Ожидание:** файл > 0 байт; открывается плеером; нет traceback PyAV в логе.
- **Доказательства:** путь файла + size; `ffprobe`/свойства файла опционально.
- **Требует PR:** —

### WIN-LIVE-01 — Live Zoom/Telemost (issue #59 context)
- **Шаги:** реальный join (не synthetic); 2–3 мин речи; stop; protocol/transcript артефакты.
- **Ожидание:** join/leave стабильны; есть транскрипт или явная причина BLOCKED (нет аккаунта).
- **Доказательства:** `session_id`, пути protocol/transcript **без** содержимого PII в JSON (только пути).
- **Требует PR:** —

### WIN-LATENCY-01 — Harness `measure-asr-latency-windows`
- **Шаги:** `scripts\measure-asr-latency-windows.cmd` (или python `-m` путь из PR #217 docs) на PS 5.1; один короткий прогон.
- **Ожидание:** JSON/лог с latency metrics; exit 0; скрипт на tip `main`.
- **Доказательства:** `metrics.latency_ms_*`; путь отчёта harness.
- **Требует PR:** — (#217 в tip `8e76710`)

### WIN-UPD-01 — Updater канала (alpha/beta/stable)
- **Шаги:** `scripts\update-jazz-scribe.cmd` (или `.ps1`) — check текущего канала; не форсировать prod без согласия владельца. Отпечаток рантайма updater — `path-size-v1` (`scripts/runtime_fingerprint.*`), отдельно от RSS/DLP.
- **Ожидание:** check отрабатывает или BLOCKED «нет update server / офлайн»; не ломает install.
- **Доказательства:** лог update check (без URL с токенами).
- **Требует PR:** —

### WIN-OLLAMA-01 — `llm ollama-status` / CLI на tip
- **Шаги:** `python -m jazz_scribe llm -h` и `llm ollama-status` на tip.
- **Ожидание:** подкоманды `ollama-install|serve|stop|status|pull` видны; status не падает (serve может быть down).
- **Доказательства:** exit codes; фрагмент help.
- **Требует PR:** — (#215 в tip `4b567ca`)

### WIN-OLLAMA-02 — `ollama-install` по манифесту (пин)
- **Шаги:** прочитать `packaging/ollama.manifest.json`; при `pin_status=unfilled` / `version=PLACEHOLDER_*` / `sha256=PLACEHOLDER_*` — **не** выдумывать hash.
- **Ожидание на момент плана:** пин **не заполнен** (`pin_status: unfilled`, PLACEHOLDER version/url/sha256) → статус кейса **BLOCKED** (`notes`: ждать owner pin; не FAIL). После pin: install без admin в portable dir, sha256 OK.
- **Доказательства:** копия полей manifest (`version`, `pin_status`, `sha256` префикс) без бинарников.
- **Требует PR:** — (код в tip; **блокер = owner pin**, не PR)

### WIN-GIGACHAT-01 — GigaChat через protocol `--provider`
- **Шаги:** по user-guide вызвать protocol path с GigaChat provider **если** есть credentials владельца.
- **Ожидание:** успешный ответ **или** BLOCKED «нет credentials» (секреты не писать).
- **Доказательства:** exit code; длина ответа без текста клиента.
- **Требует PR:** — (#215 в tip)

### WIN-SCRIBE-CMD-01 — `/scribe start|stop|note`
- **Шаги:** в чате конференции (или documented dry path): `/scribe start`, `/scribe note тест`, `/scribe stop`; проверить `manual_notes.jsonl` / секцию protocol.
- **Ожидание:** ack; заметка в одну линию; нет инъекции markdown-заголовков.
- **Доказательства:** пути артефактов; статусы команд.
- **Требует PR:** — (#223 в tip `c3e8e9c`)

### WIN-JEV-01 — Jev-гейт релизной приёмки
- **Шаги:** убедиться что релизный/CI Jev-гейт зелёный для используемого артефакта; локально — documented jev check если есть в runbook.
- **Ожидание:** артефакт с обязательным Jev gate (#210 в истории main); иначе BLOCKED «артефакт без gate».
- **Доказательства:** ссылка на check run / локальный лог.
- **Требует PR:** —

---

## Кейсы P1

### WIN-AW-03 — `JAZZ_PCM_CAPTURER=worklet` strict
- **Шаги:** форсировать worklet; на среде без AudioWorklet ожидать явную ошибку (не silent fallback).
- **Ожидание:** fail-fast с понятным сообщением **или** PASS на поддерживаемой среде.
- **Доказательства:** лог ошибки/успеха.
- **Требует PR:** — (#220)

### WIN-LATENCY-02 — Сравнение latency vs прежний capturer
- **Шаги:** прогон harness при `scriptprocessor` и `auto`/`worklet`; сравнить p50/p95.
- **Ожидание:** метрики записаны; регрессия > порога владельца → FAIL, иначе PASS; нет стенда → BLOCKED.
- **Доказательства:** таблица metrics в отчёте.
- **Требует PR:** — (#217)

### WIN-OLLAMA-03 — `ollama-serve` + `pull` модели
- **Шаги:** после **filled** pin: serve на `127.0.0.1:11434`, pull `default_model` из manifest.
- **Ожидание:** пока pin PLACEHOLDER → **BLOCKED** (тот же блокер, что WIN-OLLAMA-02). После pin: serve/pull OK; stop не трогает чужой процесс на порту.
- **Доказательства:** `ollama-status` JSON-подобный вывод; PID.
- **Требует PR:** —

### WIN-SCRIBE-CMD-02 — `/scribe note` нормализация пробелов
- **Шаги:** note с LF/CR в тексте (как допускает клиент ввода).
- **Ожидание:** одна строка в `manual_notes.jsonl`; protocol без `---` injection.
- **Доказательства:** одна sample-строка redacted.
- **Требует PR:** — (#223)

### WIN-DASH-01 — `evals dashboard` CLI
- **Шаги:** `python -m jazz_scribe evals dashboard --help` на tip; на tip `c3e8e9c` команда **отсутствует** (choices: loop/status/fetch-corpus/hillclimb).
- **Ожидание до merge #224:** **BLOCKED**, `blocked_by_pr=224`. После merge: help exit 0, генерация HTML/MD из fixture.
- **Доказательства:** stderr invalid choice **или** help text после merge.
- **Требует PR:** **#224**

### WIN-DASH-02 — history schema 2 в dashboard
- **Шаги:** после #224 — прогнать dashboard на fixture history schema 2; без #224 — BLOCKED.
- **Ожидание:** артефакт dashboard; нет traceback; schema 2 fields видны.
- **Доказательства:** путь HTML/MD; `requires_pr=224` пока open.
- **Требует PR:** **#224**

### WIN-DLP-02 — Повторный join без утечки RSS
- **Шаги:** 2× join/leave; снять RSS после второго leave.
- **Ожидание:** нет монотонного роста сверх бюджета без GC-объяснения.
- **Доказательства:** metrics до/после.
- **Требует PR:** —

---

## Кейсы P2

### WIN-PORTABLE-03 — Запись в каталог с пробелами и скобками
- **Шаги:** путь вида `C:\jazz scribe (test)\app`.
- **Ожидание:** quoting в cmd/PS не ломает launcher.
- **Доказательства:** `--version` exit 0.
- **Требует PR:** —

### WIN-CA-02 — Офлайн отказ TLS понятен
- **Шаги:** без сети / с блокировкой DNS к API.
- **Ожидание:** понятная ошибка пользователю; процесс не zombie.
- **Доказательства:** текст ошибки (без секретов).
- **Требует PR:** —

### WIN-UPD-02 — Отказ обновления не корраптит install
- **Шаги:** прервать download update (если канал позволяет).
- **Ожидание:** предыдущая версия запускается.
- **Доказательства:** `--version` после abort.
- **Требует PR:** —

### WIN-OLLAMA-04 — Чужой Ollama на 11434 не kill
- **Шаги:** если на порту чужой процесс — `ollama-stop` не должен его убивать (по help #215).
- **Ожидание:** documented behavior; BLOCKED если нельзя поднять чужой listen.
- **Доказательства:** статус порта до/после.
- **Требует PR:** —

### WIN-JEV-02 — Локальный повтор failed Jev (информативно)
- **Шаги:** при красном gate — сохранить лог, не «чинить» релиз без владельца.
- **Ожидание:** статус BLOCKED/FAIL с ссылкой на check; не маскировать.
- **Доказательства:** URL check run.
- **Требует PR:** —

---

## Покрытие чеклиста задачи

| Тема | Кейсы |
|------|-------|
| Portable | WIN-PORTABLE-01..03 |
| DLP / RAM / ~260 WARN | WIN-DLP-01..02 |
| Кириллица в путях | WIN-PORTABLE-02 |
| PowerShell 5.1 | WIN-PS51-01 (+ harness) |
| trust-system-ca | WIN-CA-01..02 |
| AudioWorklet | WIN-AW-01..03 (#220 в tip) |
| MP3 / PyAV | WIN-MP3-01 |
| Live / #59 | WIN-LIVE-01 |
| Latency / #217 | WIN-LATENCY-01..02 (#217 в tip) |
| Updater | WIN-UPD-01..02 |
| Ollama | WIN-OLLAMA-01..04 (#215 в tip; **pin PLACEHOLDER → BLOCKED install/serve/pull**) |
| GigaChat | WIN-GIGACHAT-01 |
| `/scribe` commands | WIN-SCRIBE-CMD-01..02 (#223 в tip) |
| Jev | WIN-JEV-01..02 |
| Evals dashboard | WIN-DASH-01..02 (**Требует PR #224**) |
| Синтетика ≠ PASS | протокол п.4; `synthetic_mode` |

## Сводка счётчиков (на момент плана)

| Приоритет | Всего кейсов | На tip `main` (колонка «—») | Требует PR #224 | Заведомо BLOCKED без внешнего условия |
|-----------|--------------|------------------------------|-----------------|----------------------------------------|
| P0 | 16 | 16 | 0 | WIN-OLLAMA-02 (owner pin PLACEHOLDER); опционально LIVE/CA/GigaChat без стенда |
| P1 | 7 | 5 | 2 (WIN-DASH-01..02) | WIN-OLLAMA-03 до pin |
| P2 | 5 | 5 | 0 | WIN-OLLAMA-04 без чужого listen |
| **Итого** | **28** | **26** | **2** | pin Ollama + стенды |

**Открытый PR-gate:** только **#224** (dashboard).  
**Не закрывать агентом:** issue #61 (решает владелец); черновики PR #216 / #219.  
**Уже закрыты с комментарием-ссылкой (проверено `gh`):** #53 → #215, #56 → #220. #55 на GitHub сейчас `closed` (владелец/автоclose) — повторно не трогать.

## Честность

- План **не** прогонялся на живом Windows / PowerShell 5.1 в облаке — только сверка путей и команд с tip `main`.
- Нет живого Zoom/Telemost → WIN-LIVE-\* и связанные capturer/latency = **BLOCKED**, не FAIL и не PASS. **Не** требовать и **не** прикладывать аудио/видео реальных встреч в evidence (только пути/метрики без PII).
- Placeholder Ollama pin → install/serve/pull = **BLOCKED**, не FAIL.
- Dashboard до merge #224 → **BLOCKED** + `blocked_by_pr=224`.
- Синтетический корпус / `synthetic_mode=true` → итоговый result ≠ customer PASS.
- Секреты / токены / SDK keys — никогда в JSON, логах, скриншотах.
