# Protocol LLM benches — Qwen2.5-3B/7B on probe-v6 / burned-v5

Date: 2026-12-06 (Europe/Moscow). Tip: after CI green `6e5d126`.
Runtime: `llama_cpp.server` on `127.0.0.1:8080`, weights under
`/tmp/jazz-llm-models/` (not in git). 3B ~4–10 s/call; 7B ~9–15 s/call CPU.

## Accounting

| Bank | Role |
|---|---|
| probe-v6 (`n6*`) | **active sealed honest** |
| probe-v5 (`n5*`) | burned hard-dev (report only) |
| published floors | validation / `dev_hard_ci` only |

## Results (extractive vs 3B)

| Mode | Bank | decision_recall | action_f1 | owner_acc | deadline_acc |
|---|---|---:|---:|---:|---:|
| **extractive (`none`)** | probe-v6 | 1.00 | **1.00** | 1.00 | **0.95** |
| hybrid_v2 + 3B | probe-v6 | 1.00 | 0.76 | 0.40 | 0.35 |
| hybrid_v2 + 7B | probe-v6 | 1.00 | 0.81 | 0.60 | 0.40 |
| openai_compatible + 3B | probe-v6 | 0.92 | 0.78 | 0.60 | 0.55 |
| **extractive** | burned-v5 | 1.00 | **0.90** | 1.00 | **0.67** |
| hybrid_v2 + 3B | burned-v5 | 1.00 | 0.75 | 0.54 | 0.29 |
| hybrid_v2 + 3B | validation | 0.90 | **0.59** (floor fail) | 0.89 | 0.94 |

Notes:
- All hybrid_v2 cases ran as `mode=hybrid_v2` (no silent extractive fallback).
- openai_compatible: 5/12 probe cases fell back to `mode=extractive` (schema/parse);
  7/12 `mode=full`. Aggregate still below rules on actions/deadlines.
- **Neither 3B nor 7B hybrid_v2 beats sealed extractive on probe-v6.** Reinforces
  ADR 0014 default `provider=none`; `hybrid_v2` stays opt-in.
- Validation under hybrid_v2+3B **breaks CI floors** (`action_f1=0.59`, 1 hallucination).
- 7B improves slightly over 3B on actions (0.81 vs 0.76) but deadlines stay weak (~0.40).

## Artifacts

- [`protocol-llm-hybrid_v2-3b-probe-v6-2026-12-06.json`](protocol-llm-hybrid_v2-3b-probe-v6-2026-12-06.json)
- [`protocol-llm-hybrid_v2-7b-probe-v6-2026-12-06.json`](protocol-llm-hybrid_v2-7b-probe-v6-2026-12-06.json)
- [`protocol-llm-openai_compat-3b-probe-v6-2026-12-06.json`](protocol-llm-openai_compat-3b-probe-v6-2026-12-06.json)
- [`protocol-llm-hybrid_v2-3b-burned-v5-2026-12-06.json`](protocol-llm-hybrid_v2-3b-burned-v5-2026-12-06.json)
- [`protocol-llm-hybrid_v2-3b-validation-2026-12-06.json`](protocol-llm-hybrid_v2-3b-validation-2026-12-06.json)
