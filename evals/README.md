# Eval loop artifacts

Дизайн: [`docs/design/autonomous-eval-loop-ru.md`](../docs/design/autonomous-eval-loop-ru.md).  
Dashboard: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).

| Путь | Назначение |
|------|------------|
| `state.json` | Целевой tier, streak, last_run_id (в git) |
| `baselines/` | Замороженные baseline (PR D) |
| `history/runs.jsonl` | Краткие summary прогонов (локально/CI artifact; gitignored); writer schema 2: `mean_wer`/`mean_rtf`/`metric_quality` |
| `reports/` | Markdown-сводки (gitignored) |
| `runs/` | Полные offline-отчёты по корпусам (gitignored) |
| `dashboard/` | Статический viewer (`evals dashboard` → `index.html` + `summary.md`; gitignored generated) |
| `corpora/sova_rudevices/` | Манифест выборки реального корпуса (id+sha256; аудио вне git) |

## Команды

```bat
REM CI smoke (T0 golden, perfect-hyp):
jazz-scribe.cmd evals loop --smoke --no-update-state

REM Offline до target_tier + анализ / promote:
jazz-scribe.cmd evals loop --analyze

REM Явный потолок tier:
jazz-scribe.cmd evals loop --max-tier 2 --analyze

REM Состояние:
jazz-scribe.cmd evals status

REM Статический дашборд (HTML+MD из history; без CDN/секретов):
jazz-scribe.cmd evals dashboard
REM Артефакты: evals\dashboard\index.html + summary.md
REM Пример на fixture-данных: docs\verification\evals-dashboard-example-task37\

REM One-lever hillclimb (offline noisy hyps → PR body draft, без auto-merge):
jazz-scribe.cmd evals hillclimb --lever glossary_hotwords --max-tier 1
REM Артефакты: evals\runs\hillclimb-last\hillclimb.json + hillclimb-pr.md

REM Opt-in Jev protocol judge (синтетика; нужен TYPESAFE_API_KEY, иначе skip):
jazz-scribe.cmd evals loop --jev --no-update-state

REM Offline с реальным ASR (fixture WAV, не perfect-hyp):
jazz-scribe.cmd evals loop --max-tier 2 --no-perfect-hyp --asr faster_whisper --asr-profile balanced

REM Без post-ASR polish (чистый hyp модели):
jazz-scribe.cmd evals loop --max-tier 2 --no-perfect-hyp --asr faster_whisper --asr-model medium --no-asr-polish

REM Внешний корпус реальной речи (SOVA RuDevices, tier 5; аудио в app-home cache):
pip install -e ".[evals-corpora]"
jazz-scribe.cmd evals fetch-corpus sova
jazz-scribe.cmd selftest --mode offline --corpus sova_rudevices --asr faster_whisper --asr-model medium --asr-low-memory --out-dir evals\runs\sova-local
```

Baseline polish 0.1.19: [`baselines/balanced-t0-t2-0.1.19.json`](baselines/balanced-t0-t2-0.1.19.json), отчёт [`docs/verification/asr-polish-0.1.19-ru.md`](../docs/verification/asr-polish-0.1.19-ru.md).  
SOVA RuDevices (реальная речь, T5): манифест [`corpora/sova_rudevices/manifest.json`](corpora/sova_rudevices/manifest.json), отчёт [`docs/verification/sova-rudevices-baseline-ru.md`](../docs/verification/sova-rudevices-baseline-ru.md).

Nightly: `.github/workflows/evals-nightly.yml` (schedule + `workflow_dispatch`; `--jev` при наличии `TYPESAFE_API_KEY`; optional SOVA step не валит job без сети).  
Jev fixtures: [`evals/jev/`](jev/).  
Glossary offline track (term recall / FP, без ASR): [`evals/glossary/`](glossary/).
