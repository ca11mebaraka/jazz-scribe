# Protocol golden set (synthetic)

Синтетические сценарии для оценки качества протокола. **Без реальных записей.**

## Roles (Round 6+)

| Role | IDs | Use |
|---|---|---|
| **dev** | `g*`, `h*`, `adv*` | Тюнинг рычагов / фич |
| **validation** | `pp*` | Выбор порогов и CI floors |
| **test** | `ho*` | **Заморожен**; открывать только перед релизом |
| **probe** | `np*` | Слепой anti-overfit: фразы → один замер → разбор; не тюнить под него в том же раунде |

Протокол: см. `docs/verification/protocol-split-roles-2026-12-06.md`.

На каждый кейс: `transcript.txt`, `participants.json`, `expected.protocol.json`, `notes.md`.

Локальный scorer: `python -m jazz_scribe.llm.golden_score` (печатает `by_split`).
Сводные floors: `python -m jazz_scribe.llm.suite_metrics`.
