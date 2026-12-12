# Agent notes (jazz-scribe)

## Independent audit

Внешний аудитор Dot работает по [`AUDIT_PROTOCOL.md`](AUDIT_PROTOCOL.md).

- Центральный issue: [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) — не закрывать.
- Зеркало: [`docs/audit/`](docs/audit/).
- Audit findings: закрывает только Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`; в PR remediation — `Refs`, не `Closes`/`Fixes`/`Resolves`.
- Обычные implementation issues закрывает исполнитель сразу при merge PR (комментарий со ссылкой); `[DONE]` в заголовке запрещён.
- Cursor rule: [`.cursor/rules/audit-protocol.mdc`](.cursor/rules/audit-protocol.mdc).
