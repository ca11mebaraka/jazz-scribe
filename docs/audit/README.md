# Независимый аудит (Dot)

Индекс долговременного контура аудита по [`AUDIT_PROTOCOL.md`](../../AUDIT_PROTOCOL.md).

## Центральный Issue

Постоянный журнал циклов / ACK / handoff (не закрывать):

- **[#226 — `[AUDIT] Independent quality & security audit`](https://github.com/ca11mebaraka/jazz-scribe/issues/226)**

## Запуск координатора

- **`trigger: manual`** — автозапуск Cursor по `[AUDIT]` / `AUDIT_RUN` **не подтверждён** (Automation для репо не проверена; `cursor-subscriptions` не умеет issues/comments; Actions на `issues`/`issue_comment` нет).
- Пока владелец не включит и не подтвердит automation/расписание — координатора запускают вручную; в ACK всегда `trigger: manual` (§3.3).
- Feasibility (факты владельцу): store `internal/audit-trigger-feasibility-ru.md` (sibling bc-077a5d8d).

Известные блокеры автономности (не выдумка): Cursor App на установке **без** фактического `issues:write` (и `actions:write`) → ACK/RESPONSE в Issue от `cursor[bot]` недоступны; канал записи Dot→GitHub **не проверен**; GitHub **private vulnerability reporting выключен** (`enabled: false`).

## Файлы

| Путь | Назначение |
|------|------------|
| [`BASELINE.md`](BASELINE.md) | Ссылки на accepted ADR / требования; пробелы — `UNMAPPED` |
| [`STATE.json`](STATE.json) | Зеркало состояния (§8 протокола); кэш, не канон статуса finding |
| [`runs/`](runs/) | Переносы безопасного содержания AUDIT RUN / VERIFY |

## Правила команды (кратко)

- Findings: отдельные Issues; remediation PR → `Refs #<audit_issue>`, **не** `Closes`/`Fixes`/`Resolves`.
- Canonical finding закрывает **только Dot** после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`.
- Шаблоны `AUDIT_RESPONSE` / статусы — в протоколе §6–§7; здесь не дублируем.
- Процесс трекера: [`docs/tracker-process-ru.md`](../tracker-process-ru.md).
- Backlog-секция: [`docs/backlog.md`](../backlog.md) → Audit findings.

## Безопасность

Секреты, ПДн, exploit details и точные location чувствительных неустранённых уязвимостей в публичные комментарии и эти файлы **не** кладём (§10 протокола). Пока private vulnerability reporting выключен — чувствительные findings только через согласованный приватный канал владельца.
