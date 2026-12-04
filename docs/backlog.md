# Backlog board (Markdown)

> **Трекер:** GitHub Issues + этот файл. GitHub Projects и кастомные Labels **не используем**. См. [`CONTRIBUTING.md`](../CONTRIBUTING.md).
>
> Эпики: [#2](https://github.com/ca11mebaraka/jazz-scribe/issues/2) M0 ✓, [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) M1, [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) live join, [#6](https://github.com/ca11mebaraka/jazz-scribe/issues/6) M2 ✓, [#8](https://github.com/ca11mebaraka/jazz-scribe/issues/8) M3.

Колонки: **Backlog** → **Ready** → **In progress** → **In review** → **Done**.

---

## Epics (M0–M5)

| Epic | Milestone | Issue | Goal |
|------|-----------|-------|------|
| M0 Основание | M0 | **#2** ✓ | Foundation |
| M1 Исследование | M1 | **#3** | ADRs; live join → #4 |
| M2 Скелет пайплайна | M2 | **#6** ✓ | Simulator + transcript |
| M3 Протокол LLM | M3 | **#8** | Providers, protocol.md, none mode |
| M4 Упаковка Windows | M4 | TBD | Portable zip |
| M5 Harden & accept | M5 | TBD | Live acceptance |

---

## Board

### Done

| ID | Task | Notes |
|----|------|-------|
| M0 / M1 docs / M2 skeleton | Merged #5, #7 |
| ADR-0003/0004/0005 | accepted |

### In progress

| ID | Task | Role | Notes |
|----|------|------|-------|
| M3-protocol | LLM layer + protocol.md | LLM | Epic **#8**; branch `cursor/m3-protocol-llm-26ab` |

### Ready

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M1-live-join-proto | Live SDK join + PCM | #4 | Integration | Тестовая комната через Secrets; не блокирует M3/M4 |

### Backlog

| ID | Task | Epic | Role | Acceptance criteria |
|----|------|------|------|---------------------|
| M2-real-asr-plugin | GigaAM/faster-whisper engine | M2/M4 | ASR | Config switch; mock for CI |
| M2-bridge-node | JS bridge IPC stub | M2 | Integration | ipc.md compatible |
| M3-live-local-llm | Smoke vs real Ollama | M3 | LLM | Optional; localhost only |
| M4-portable-zip | Release zip no-admin | M4 | DevOps | Win10/11 user account |
| M5-live-accept | Live acceptance | M5 | QA | testing.md checklist |

---

## Customer blockers / decisions

| Item | Status |
|------|--------|
| Тестовая комната (#4) | Пришлёт через Secrets по запросу; **не блокер M3** |
| Cloud LLM / portable / tracker | Решено |
| Merge policy | Squash при CI+review+AC+docs |
