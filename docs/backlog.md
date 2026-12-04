# Backlog board (Markdown)

> **Трекер:** GitHub Issues + этот файл. GitHub Projects и кастомные Labels **не используем** (решение заказчика). См. [`CONTRIBUTING.md`](../CONTRIBUTING.md).
>
> Эпики: [#2](https://github.com/ca11mebaraka/jazz-scribe/issues/2) M0, [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) M1, [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) live join.

Колонки: **Backlog** → **Ready** → **In progress** → **In review** → **Done**.

Один PR ↔ один issue. Задачи без критериев приёмки не берутся в работу. Тип / роль / приоритет / этап пишутся в теле issue и в таблице ниже.

---

## Epics (M0–M5)

| Epic | Milestone | Issue | Goal |
|------|-----------|-------|------|
| M0 Основание | M0 | **#2** | Репозиторий, шаблоны, CI-каркас, docs, процесс |
| M1 Исследование | M1 | **#3** | Spikes + ADR: join, ASR, LLM, упаковка |
| M2 Скелет пайплайна | M2 | TBD | Join, roster, tracks, сегменты, ASR → transcript |
| M3 Протокол LLM | M3 | TBD | Провайдеры, шаблоны, protocol.md, длинные встречи |
| M4 Упаковка Windows | M4 | TBD | Portable zip, no-admin runbook, release artifacts |
| M5 Harden & accept | M5 | TBD | Simulator CI, live acceptance, retention, polish |

---

## Board

### Done

| ID | Task | Role | Notes |
|----|------|------|-------|
| M1-spike-join-docs | Spike+ADR SaluteJazz (docs) | Integration | ADR-0001 proposed; live pending |
| M1-spike-asr-docs | Spike+ADR ASR (docs) | ASR | ADR-0002 proposed; Win/live bench pending |
| M1-spike-llm-docs | Spike+ADR LLM | LLM | ADR-0003 proposed; cloud policy fixed (local default) |
| M1-spike-packaging-docs | Spike+ADR packaging | DevOps | ADR-0004 **accepted** |
| M1-adr-language | ADR-0005 language split | Architect | ADR-0005 **accepted** |
| M0-verify-ci | CI green на PR #5 | DevOps | windows-latest green |
| M0-tracker-docs | Трекер = Issues + backlog.md | Coordinator | Projects/Labels out of scope |

### Canceled

| ID | Task | Notes |
|----|------|-------|
| M0-labels | Создать GitHub Labels | Не нужно — решение заказчика |
| M0-projects | GitHub Projects board | Не нужно — решение заказчика |

### In review

| ID | Task | Role | AC summary |
|----|------|------|------------|
| M0-scaffold | Foundation + M1 ADRs on `cursor/m0-m1-foundation-26ab` | Architect + DevOps + Tech Writer | PR **#5** (ждёт merge заказчиком) |

### In progress

| ID | Task | Role |
|----|------|------|
| — | | |

### Ready

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M0-issue-breakdown | Child-issues под #2/#3 по мере нужды | M0 #2 | Coordinator | Issues с AC; иначе строки этой доски |
| M1-live-join-proto | Live-прототип SDK join + PCM | M1 #3 / #4 | Integration | Новый агент/VM с `JAZZ_SDK_KEY`; тестовая комната; два PCM; ключ не в логах |

### Backlog

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M2-ingest | Transport contract + ingest | M2 | Architect / Integration | Спека; unit tests |
| M2-roster | Participants journal | M2 | Integration | participants.json + events.jsonl |
| M2-asr-incremental | Segment → ASR → flush | M2 | ASR | Падение сохраняет flushed lines |
| M2-meeting-folder | Meeting store layout | M2 | Architect | Как в data-flows |
| M3-llm-providers | openai_compatible + none (+ GigaChat) | M3 | LLM | Config switch; local default; secrets via env |
| M3-protocol-templates | Русские шаблоны протокола | M3 | LLM / Tech Writer | protocol.md на эталоне |
| M4-portable-zip | Release zip no-admin | M4 | DevOps | Чистая учётка Win10/11 |
| M5-room-sim | Room simulator in CI | M5 | QA | Green без живой комнаты |
| M5-live-accept | Live acceptance | M5 | QA | Чеклист testing.md |
| M5-retention | Retention / purge | M5 | Architect / Tech Writer | Документировано и проверено |

---

## Customer blockers / decisions

| Item | Status |
|------|--------|
| `JAZZ_SDK_KEY` в Secrets Cursor | Добавлен; на старых VM может отсутствовать — прототипы на новых агентах |
| Тестовая комната + пароль | **Нет** — live join (#4) pending; **не** блокирует старт M2 на фикстурах |
| Облачные LLM | **Решено:** разрешены; default = локальная; облако optional — ADR-0003 |
| Portable Python/Node/Chromium в профиле | **Решено: OK** — ADR-0004/0005 accepted |
| GitHub Projects / Labels | **Не используем** — Issues + `docs/backlog.md` |
| Merge PR #5 | Ждём заказчика; после merge → M2 |
