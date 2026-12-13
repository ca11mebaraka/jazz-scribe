# Agent notes (jazz-scribe)

## Independent audit

Внешний аудитор Dot работает по [`AUDIT_PROTOCOL.md`](AUDIT_PROTOCOL.md).

- Центральный issue: [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) — не закрывать.
- Зеркало: [`docs/audit/`](docs/audit/).
- Audit findings: закрывает только Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`; в PR remediation — `Refs`, не `Closes`/`Fixes`/`Resolves`.
- Обычные implementation issues закрывает исполнитель сразу при merge PR (комментарий со ссылкой); `[DONE]` в заголовке запрещён.
- Cursor rule: [`.cursor/rules/audit-protocol.mdc`](.cursor/rules/audit-protocol.mdc).

## Документация: синхронизация с кодом (обязательно)

PR, который меняет **CLI / конфигурацию / упаковку / поведение в эксплуатации**, в **том же PR** обновляет:

- `docs/runbook/**` (хотя бы затронутые сценарии: user-guide, troubleshooting, portable-windows, …);
- `docs/cli-options-ru.md` и `docs/cli-options-en.md` (через каталог/`cli-options.yaml`, без ручного drift).

Изменение **архитектуры или принятого решения** обновляет `docs/architecture/`, `docs/design/` и/или ADR в `docs/adr/`.

Смена статуса эпика, finding или открытого блокера — синхронизирует [`docs/backlog.md`](docs/backlog.md) с живым GitHub (не выдавать желаемое за сделанное).

Секреты, ключи, пароли комнат и реальные транскрипты встреч **не** коммитить и не класть в issues/PR/логи.

## Перед релизом (блокирующая сверка документации)

1. Корневой [`README.md`](README.md) начинается с **продуктового** описания для конечного пользователя, затем технический блок для разработчиков; бейдж Release сохраняется.
2. Эксплуатационные (`docs/runbook/**`, CLI options) и проектные (`docs/architecture/`, `docs/design/`, ADR, `docs/backlog.md`) документы актуальны относительно tip.
3. [`CHANGELOG.md`](CHANGELOG.md) и `docs/release-notes/vX.Y.Z-ru.md` заполнены по **фактическим** PR релиза.
4. В приёмке релиза проверка документации — **блокирующий** пункт (см. [`docs/runbook/qa-agent-release-acceptance-ru.md`](docs/runbook/qa-agent-release-acceptance-ru.md) и `python scripts/release_checklist.py`: `docs-version-refs`, `docs-local-links`, `portable-docs-paths`, …).
5. Не мержить и не тегировать релиз без решения владельца после QA и security review.

## Закрытие issues

- Исполнитель закрывает issue **сразу при merge** PR комментарием со ссылкой на PR/релиз.
- Писать `[DONE]` в заголовке **вместо** закрытия — запрещено.
- Audit findings — только Dot (см. выше).
