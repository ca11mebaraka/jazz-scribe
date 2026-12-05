# Jev protocol judge fixtures

Synthetic golden cases for TypeSafe Jev (wave 1). **No real meeting recordings.**

Each `*.json` has `state`, `questions` (`noul` / `choice` / `score`), and `expect`
thresholds (`<name>.noul_min` / `<name>.noul_max`).

Run (opt-in; needs `TYPESAFE_API_KEY`):

```bat
jazz-scribe.cmd evals loop --jev --no-update-state
```

CI smoke stays offline without `--jev`. See `docs/design/jev-testing-ru.md`.
