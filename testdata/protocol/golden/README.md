# Protocol golden set (synthetic)

Синтетические сценарии для оценки качества протокола. **Без реальных записей.**

## Splits

- **dev** — можно тюнить рычаги (easy `g*` + hard `h*`).
- **heldout** (`ho*`) — только отчёт метрик; **не** подгонять правила.

На каждый кейс: `transcript.txt`, `participants.json`, `expected.protocol.json`, `notes.md`.

Локальный scorer: `python -m jazz_scribe.llm.golden_score` (печатает `by_split`).
