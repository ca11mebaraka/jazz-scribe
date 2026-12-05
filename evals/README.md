# Eval loop artifacts

См. дизайн: [`docs/design/autonomous-eval-loop-ru.md`](../docs/design/autonomous-eval-loop-ru.md).

| Путь | Назначение |
|------|------------|
| `state.json` | Целевой tier, streak, пороги (коммитится) |
| `baselines/` | Замороженные baseline-отчёты по профилю |
| `history/` | Краткие summary прогонов (полные jsonl — CI artifacts) |
| `reports/` | Markdown-сводки (локально / artifacts; крупные не в git) |

Реализация раннера — последующие PR (B–E).
