# Eval loop dashboard

Генератор: `jazz-scribe evals dashboard` (см. issue [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108)).

Локально / nightly пишет сюда:

- `index.html` — self-contained (без CDN)
- `summary.md` — таблица runs / regressions / Jev / state

Файлы generated **gitignore**’ятся. Пример HTML на тестовой history:  
[`docs/verification/evals-dashboard-example-task37/`](../../docs/verification/evals-dashboard-example-task37/).

**Честность:** `perfect_hyp` / `mode=smoke` → `metric_quality=synthetic`; не путать с measured ASR. RTF-регрессия (+25%) только для пары measured.
