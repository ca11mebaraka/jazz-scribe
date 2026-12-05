# Protocol golden set (synthetic)

Синтетические сценарии для оценки качества протокола. **Без реальных записей.**

## Roles (Round 6+)

| Role | IDs | Use |
|---|---|---|
| **dev** | `g*`, `h*`, `adv*`, burned `np*` | Тюнинг рычагов / фич |
| **validation** | `pp*` | Выбор порогов и CI floors (**published**) |
| **test** | `ho*` | **Заморожен**; открывать только перед релизом |
| **probe** | `n3*` | Слепой anti-overfit (**honest**): sealed → один замер; не тюнить в том же раунде |

Протокол: см. `docs/verification/protocol-split-roles-2026-12-06.md`.

На каждый кейс: `transcript.txt`, `participants.json`, `expected.protocol.json`, `notes.md`.

Локальный scorer: `python -m jazz_scribe.llm.golden_score` (печатает `by_split`).
Сводные floors: `python -m jazz_scribe.llm.suite_metrics`.
