# Документация jazz-scribe

Актуально для релизов **0.1.x** (пакет **v0.1.36**). Язык операторских документов — русский.  
Главный архитектурный снимок: [`architecture/README.md`](architecture/README.md).  
Финальная синхронизация docs после ночи: [`verification/docs-final-sync-2026-12-06-ru.md`](verification/docs-final-sync-2026-12-06-ru.md).

## Оглавление

| Раздел | Содержание |
|--------|------------|
| [architecture/](architecture/README.md) | Компоненты, потоки, eval/release mermaid, C4 |
| [adr/](adr/README.md) | ADR 0001–0017 (0016 каналы full/logic; 0017 ASR ORT/Silero оценка) |
| [runbook/](runbook/README.md) | Установка, live, ASR/bridge, update, user guide |
| [runbook/chaos-soak-ru.md](runbook/chaos-soak-ru.md) | Chaos-soak + live resilience mock |
| [runbook/release-windows-ru.md](runbook/release-windows-ru.md) | Репетиция релиза / SHA256 / checklist |
| [runbook/release-channels-ru.md](runbook/release-channels-ru.md) | Каналы релизов full и logic (операторский) |
| [runbook/llm-local.md](runbook/llm-local.md) | Локальный LLM / hybrid |
| [runbook/troubleshooting-ru.md](runbook/troubleshooting-ru.md) | preflight, 48 кГц, ASR-очередь, Windows RSS, … |
| [runbook/user-guide-ru.md](runbook/user-guide-ru.md) | Руководство пользователя (doctor / preflight / live) |
| [live-operator-runbook-ru.md](live-operator-runbook-ru.md) | Памятка оператора: лайв за 5 мин, сбои, диагностика |
| [cli-reference-ru.md](cli-reference-ru.md) | CLI ↔ `--help` (doctor, preflight, chaos-soak, glossary) + updater |
| [cli-options-ru.md](cli-options-ru.md) / [cli-options-en.md](cli-options-en.md) | Полные таблицы опций (генерируются из `cli-options.yaml`; `--explain` / `--lang`) |
| [config/](config/README.md) | Секреты, ASR, LLM, chat ACL |
| [privacy.md](privacy.md) | Приватность и retention |
| [testing.md](testing.md) | Слои тестов и acceptance |
| [test-cases-use-cases-ru.md](test-cases-use-cases-ru.md) | Каталог use-case кейсов к утру 2026-12-07 |
| [design/](design/) | Дизайн selftest / eval / chat / Jev / jargon / ASR roadmap |
| [design/release-channels-ru.md](design/release-channels-ru.md) | Дизайн каналов релизов full / logic |
| [verification/](verification/) | Отчёты и evidence прогонов (ночь 2026-12-06) |
| [release-notes/v0.1.23-ru.md](release-notes/v0.1.23-ru.md) | Заметки кандидата 0.1.23 |
| [morning-checklist-ru.md](morning-checklist-ru.md) | Утренний чеклист после ночной смены |
| [plans/](plans/) | Планы реализации |
| [research/](research/) | Исследования (могут содержать устаревшие model id); closeout M1: [`research/m1-epic-closeout-2026-12-11-ru.md`](research/m1-epic-closeout-2026-12-11-ru.md) |
| [backlog.md](backlog.md) | Трекер задач (Issues + Markdown) |
| [tracker-process-ru.md](tracker-process-ru.md) | Процесс закрытия issues |
| [audit/](audit/README.md) | Независимый аудит Dot (протокол в корне [`AUDIT_PROTOCOL.md`](../AUDIT_PROTOCOL.md); журнал [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226)) |
| [licenses-ru.md](licenses-ru.md) | Лицензии / SBOM |
| [`examples/mock-first-meeting/`](../examples/mock-first-meeting/) | Offline mock: doctor → simulate → protocol |

Корневой [`README.md`](../README.md) — сначала продуктовое описание для пользователя, затем технический блок (архитектура, установка для разработчиков, ASR, env, тесты).

Правила синхронизации docs с кодом и релизный docs-gate: [`../AGENTS.md`](../AGENTS.md), [`runbook/qa-agent-release-acceptance-ru.md`](runbook/qa-agent-release-acceptance-ru.md).