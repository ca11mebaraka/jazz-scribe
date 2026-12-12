# Contributing to jazz-scribe

Спасибо за вклад. Репозиторий публичный: **секреты никогда не коммитятся** (пароли комнат, API-ключи, токены). Работа рассчитана на Windows 10/11 **без прав администратора**.

## Трекер задач

Официальный трекер проекта — **GitHub Issues** + доска в Markdown [`docs/backlog.md`](docs/backlog.md).

- Эпики и задачи ведутся как Issues (критерии приёмки обязательны).
- Колонки Backlog / Ready / In progress / In review / Done и сводка эпиков — в `docs/backlog.md`; координатор поддерживает файл актуальным.
- **GitHub Projects не используем** (решение заказчика). Не запрашивать права на Projects.
- Кастомные **Labels не требуются**; тип/роль/приоритет/этап указываются в теле issue и в строках бэклога. Не запрашивать права на метки.
- Процесс закрытия: [`docs/tracker-process-ru.md`](docs/tracker-process-ru.md). Исполнитель закрывает свой implementation issue сразу при merge PR (комментарий со ссылкой); `[DONE]` в заголовке запрещён.
- **Независимый аудит (Dot):** [`AUDIT_PROTOCOL.md`](AUDIT_PROTOCOL.md). Findings — исключение: в remediation PR только `Refs #<audit_issue>` (не `Closes`/`Fixes`/`Resolves`); закрывает Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`. Постоянный журнал: [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226).

## Ветки и PR

- **Предпочтительный путь:** ветка + pull request в `main`.
- Именование веток: `type/short-name` (например `feature/pcm-bridge`, `fix/transcript-flush`, `spike/salutejazz-sdk`, `docs/privacy`). Cloud-агенты могут использовать префикс `cursor/…`.
- **Один PR ↔ один issue.** В описании PR укажите `Closes #N` для **implementation** issue.
- Для **audit finding** issues: `Refs #N` вместо `Closes`/`Fixes`/`Resolves` (см. `AUDIT_PROTOCOL.md` §6).
- Документация обновляется в том же PR/коммите, что и код.
- **Исключение (права GitHub App):** если Create Pull Request возвращает **403**, допустим **прямой push в `main`** после зелёного CI и независимого ревью (issue / внутренний review). Подробности: [`docs/adr/0011-direct-push-main.md`](docs/adr/0011-direct-push-main.md). Когда права на PR есть — снова PR-first.

## Слияние PR (координатор / исполнители)

Заказчик разрешил **squash-merge** своих PR при выполнении **всех** условий:

1. CI на `windows-latest` зелёный
2. Независимое ревью по чек-листу PR пройдено (не автор)
3. Критерии приёмки issue выполнены
4. Документация и ADR (если нужно) обновлены

**Не сливать**, если: красный CI; есть нерешённые замечания ревью; PR меняет уже согласованные решения заказчика (сначала спросить). После слияния: удалить head-ветку и закрыть связанный issue (`Closes #N` или вручную).

## Conventional Commits

Сообщения коммитов: `type(scope): summary`.

Примеры типов: `feat`, `fix`, `docs`, `chore`, `test`, `refactor`, `ci`, `build`, `spike`.

Примеры:

```
chore(m0): scaffold repository foundation
docs(adr): accept 0002 asr default model
feat(asr): incremental segment writer
```

## Цикл работы над задачей

Каждая задача — цикл (не один проход), **максимум 5 итераций**:

1. **Plan** — прочитать issue, ADR и тесты; краткий план и тест-кейсы.
2. **Test first** — сначала падающие тесты (юнит / фикстуры).
3. **Implement** — минимальная реализация.
4. **Verify** — тесты, линтер, проверка на Windows (CI `windows-latest`).
5. **Review** — независимый ревьюер по чек-листу PR.
6. **Fix** — замечания возвращают на Implement; при исчерпании лимита или повторе одной ошибки — стоп, комментарий в issue, эскалация координатору.

Запрещены бесконечные циклы и «подгонка тестов» под сломанный код.

## Definition of Done

Задача готова, когда выполнено всё:

- [ ] Критерии приёмки issue закрыты
- [ ] Код + тесты + документация в одном PR (или одном push на `main` по ADR-0011)
- [ ] ADR при значимом решении (новый ADR, не правка accepted)
- [ ] CI зелёный на `windows-latest`
- [ ] Нет секретов в коде, логах, артефактах
- [ ] Учтено ограничение no-admin (если применимо)
- [ ] PR одобрен ревьюером (не автором) **или** эквивалентное ревью при direct-push
- [ ] CHANGELOG обновлён при пользовательски заметных изменениях
- [ ] `docs/backlog.md` обновлён (статус задачи / эпика)

## Шаблоны

- Issues: `.github/ISSUE_TEMPLATE/` (`bug`, `feature`, `spike`) — секция **критериев приёмки обязательна**. В шаблоне укажите тип/этап/роль текстом (без зависимости от GitHub Labels).
- PR: `.github/PULL_REQUEST_TEMPLATE.md`.

## Локальная проверка

```bat
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m pytest -q
```
