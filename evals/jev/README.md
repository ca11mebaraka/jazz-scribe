# Jev protocol judge fixtures

Synthetic golden cases for TypeSafe Jev (wave 1). **No real meeting recordings.**

Each `*.json` has `state`, `questions` (`noul` / `choice` / `score`), and `expect`
thresholds (`<name>.noul_min` / `<name>.noul_max`). Synthetic only — no real meetings.

Cases cover action coverage, missing actions, hallucinations, owner/deadline
attribution, self-corrected numbers, empty brainstorms, and ASR-noise transcripts.

Run (opt-in; needs `TYPESAFE_API_KEY`):

```bat
jazz-scribe.cmd evals loop --jev --no-update-state
```

Local (offline) protocol judge for the expanded golden set:

```bat
python -m jazz_scribe.llm.golden_score
```

CI smoke stays offline without `--jev`. See `docs/design/jev-testing-ru.md`.
