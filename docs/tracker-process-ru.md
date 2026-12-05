# Правило трекера (GitHub Issues + backlog)

Трекер проекта: **только GitHub Issues** и [`docs/backlog.md`](backlog.md). Без GitHub Projects и без кастомных меток.

## При завершении задачи

1. Агент **в том же шаге** закрывает свой issue (комментарий со ссылкой на PR/релиз/коммит + `state=closed`).
2. Обновляет строку в `docs/backlog.md` (перенос в Done / правка статуса).
3. **Не создаёт** тестовые, probe и «perm-check» issues.

Если закрытие/комментарий недоступны (GitHub App 403 на PATCH/comment), агент **не обходит** права: фиксирует блокер в отчёте и оставляет список issues владельцу репозитория.

Утренний ручной список (закрыть issues, Release dry-run, Ollama, Windows-прогон): [`docs/morning-checklist-ru.md`](morning-checklist-ru.md).

После ночных волн агент обновляет [`docs/backlog.md`](backlog.md) (Done / Ready / заметки) в том же пуше, что и код/отчёты. CI проверять **по SHA пуша**, не по tip ветки (concurrency на main не отменяет чужие runs).
