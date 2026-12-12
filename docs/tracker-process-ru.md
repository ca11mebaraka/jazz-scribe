# Правило трекера (GitHub Issues + backlog)

Трекер проекта: **только GitHub Issues** и [`docs/backlog.md`](backlog.md). Без GitHub Projects и без кастомных меток.

Контракт внешнего аудита: [`AUDIT_PROTOCOL.md`](../AUDIT_PROTOCOL.md). Зеркало: [`docs/audit/`](audit/). Постоянный журнал: [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226).

## При завершении задачи

1. Агент **в том же шаге** закрывает свой **implementation** issue (комментарий со ссылкой на PR/релиз/коммит + `state=closed`).
2. Обновляет строку в `docs/backlog.md` (перенос в Done / правка статуса).
3. **Не создаёт** тестовые, probe и «perm-check» issues.
4. **`[DONE]` в заголовке issue запрещён.**

Если закрытие/комментарий недоступны (GitHub App 403 на PATCH/comment), агент **не обходит** права: фиксирует блокер в отчёте и оставляет список issues владельцу репозитория.

## Исключение: audit findings (приоритет над авто-закрытием)

Полный контракт — `AUDIT_PROTOCOL.md` §6–§7. Кратко:

- Canonical `[AUDIT]…` finding **не** закрывается merge remediation PR и **не** получает `Closes` / `Fixes` / `Resolves` в PR.
- В remediation PR: только `Refs #<audit_issue>`. При необходимости — отдельный implementation issue со штатным `Closes #<implementation_issue>`.
- Closing / финальный статус finding: **только Dot** после `VERIFIED`, `FALSE_POSITIVE` или явно документированного `RISK_ACCEPTED` (решение владельца).
- Постоянный issue [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) **никогда** не закрывать в штатной работе.
- Ответ команды на finding: шаблон `AUDIT_RESPONSE` в протоколе §6 (здесь не дублируется).

Утренний ручной список (закрыть issues, Release dry-run, Ollama, Windows-прогон): [`docs/morning-checklist-ru.md`](morning-checklist-ru.md).

После ночных волн агент обновляет [`docs/backlog.md`](backlog.md) (Done / Ready / заметки) в том же пуше, что и код/отчёты. CI проверять **по SHA пуша**, не по tip ветки (concurrency на main не отменяет чужие runs).
