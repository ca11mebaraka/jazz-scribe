# Backlog board (Markdown)

> **Трекер:** GitHub Issues + этот файл. GitHub Projects и кастомные Labels **не используем** (решение заказчика). См. [`CONTRIBUTING.md`](../CONTRIBUTING.md).
>
> Эпики: [#2](https://github.com/ca11mebaraka/jazz-scribe/issues/2) M0 (closed), [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) M1, [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) live join, [#6](https://github.com/ca11mebaraka/jazz-scribe/issues/6) M2.

Колонки: **Backlog** → **Ready** → **In progress** → **In review** → **Done**.

Один PR ↔ один issue. Задачи без критериев приёмки не берутся в работу. Тип / роль / приоритет / этап пишутся в теле issue и в таблице ниже.

---

## Epics (M0–M5)

| Epic | Milestone | Issue | Goal |
|------|-----------|-------|------|
| M0 Основание | M0 | **#2** (done) | Репозиторий, шаблоны, CI-каркас, docs, процесс |
| M1 Исследование | M1 | **#3** | Spikes + ADR; live join остаётся в #4 |
| M2 Скелет пайплайна | M2 | **#6** | Ingest, roster, сегменты, mock ASR → transcript |
| M3 Протокол LLM | M3 | TBD | Провайдеры, шаблоны, protocol.md, длинные встречи |
| M4 Упаковка Windows | M4 | TBD | Portable zip, no-admin runbook, release artifacts |
| M5 Harden & accept | M5 | TBD | Simulator CI, live acceptance, retention, polish |

---

## Board

### Done

| ID | Task | Role | Notes |
|----|------|------|-------|
| M0-scaffold | Foundation + M1 ADRs | Team | Merged PR #5; issue #2 closed |
| M1-spike-* / ADR-0004/0005 | Research docs | Team | 0004/0005 accepted; 0001–0003 proposed |
| M0-tracker-docs | Issues + backlog.md | Coordinator | No Projects/Labels |
| M0-verify-ci | CI green | DevOps | windows-latest |

### Canceled

| ID | Task | Notes |
|----|------|-------|
| M0-labels | GitHub Labels | Не используем |
| M0-projects | GitHub Projects | Не используем |

### In review

| ID | Task | Role | AC summary |
|----|------|------|------------|
| — | | | |

### In progress

| ID | Task | Role | Notes |
|----|------|------|-------|
| M2-skeleton | Pipeline skeleton on fixtures | Architect / Integration / ASR | Epic **#6**; branch `cursor/m2-pipeline-skeleton-26ab` |

### Ready

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M1-live-join-proto | Live SDK join + PCM | M1 #3 / #4 | Integration | Новый агент + тестовая комната; ключ не в логах |

### Backlog

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M2-real-asr-plugin | Подключить GigaAM/faster-whisper за AsrEngine | M2/M4 | ASR | Config switch; mock остаётся для CI |
| M2-bridge-node | JS bridge stub emitting IPC v1 | M2 | Integration | Совместим с `docs/architecture/ipc.md` |
| M3-llm-providers | openai_compatible + none (+ GigaChat) | M3 | LLM | Local default; `allow_cloud` opt-in |
| M3-protocol-templates | Русские шаблоны протокола | M3 | LLM / Tech Writer | protocol.md на эталоне |
| M4-portable-zip | Release zip no-admin | M4 | DevOps | Чистая учётка Win10/11 |
| M5-live-accept | Live acceptance | M5 | QA | Чеклист testing.md |
| M5-retention | Retention / purge | M5 | Architect / Tech Writer | Документировано |

---

## Customer blockers / decisions

| Item | Status |
|------|--------|
| `JAZZ_SDK_KEY` | В Secrets; live join на новых агентах |
| Тестовая комната | **Нет** — #4 pending; M2 на симуляторе |
| Cloud LLM / portable runtimes | Решено (ADR-0003/0004/0005) |
| Projects / Labels | Не используем |
| Merge policy | Координатор squash-merge при green CI + review + AC + docs |
