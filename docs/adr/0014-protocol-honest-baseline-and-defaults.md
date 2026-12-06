---
status: accepted
date: 2026-12-06
accepted: 2026-12-06
deciders:
  - Protocol / night QA
consulted:
  - Coordinator
  - Customer (open decisions below)
---

# ADR 0014: Honest protocol baseline, product defaults, customer decisions

## Context and Problem Statement

After ITN (`db6cbb6`) and general commitment/EN extractor work, we have **two
honest sealed banks** (v5 burned after measurement; v6 active) plus LLM/hybrid-v2
paths. Product needs a single clear statement of: (1) the honest rules baseline,
(2) what ships by default, (3) what the customer must decide.

## Honest rules baseline (Europe/Moscow)

| Bank | Status | action_f1 | deadline_acc | notes |
|---|---|---:|---:|---|
| probe-v4 | burned (ITN-contaminated) | 0.56 | 0.83 | do not cite as sealed |
| probe-v5 | burned (measured) | **0.90** after commitment fixes (was 0.36) | **0.67** | ITN only partial |
| **probe-v6** | **active sealed** | **1.00** after / **0.33** before | **0.95** after | class-general fixes |
| validation (published) | CI floor | ≥0.98 | 1.00 | unchanged |

Sources: ADR 0013; [`protocol-probe-v5-oneshot-2026-12-06.md`](../verification/protocol-probe-v5-oneshot-2026-12-06.md);
[`protocol-probe-v6-oneshot-2026-12-06.md`](../verification/protocol-probe-v6-oneshot-2026-12-06.md).

**Current honest claim:** extractive rules on sealed **probe-v6** score ~**1.0 / 0.95**
after general commitment/EN work; burned v5 shows the same fixes generalize on
actions (~0.90) while deadlines remain the harder gap (~0.67).

### Local 3B/7B benches (llama.cpp, 2026-12-06)

On sealed probe-v6, **neither Qwen2.5-3B nor 7B Q4** beats extractive under
`hybrid_v2` / full openai-compat:

| Mode | action_f1 | deadline_acc |
|---|---:|---:|
| extractive | 1.00 | 0.95 |
| hybrid_v2 + 3B | 0.76 | 0.35 |
| hybrid_v2 + 7B | 0.81 | 0.40 |
| openai_compatible + 3B | 0.78 | 0.55 |

Burned-v5: extractive 0.90/0.67 vs hybrid_v2+3B 0.75/0.29. Validation under
hybrid_v2+3B fails floors (action_f1 0.59). Evidence:
[`protocol-llm-3b-probe-v6-2026-12-06.md`](../verification/protocol-llm-3b-probe-v6-2026-12-06.md).

## Decision Outcome — defaults

| Setting | Default | Rationale |
|---|---|---|
| `llm.provider` | **`none`** (extractive) | CI/offline; strongest decision_recall; no cloud |
| When local Ollama/llama.cpp is up | recommend **`hybrid_v2`** (opt-in) | rules keep decisions; LLM proposes actions; rules normalize owner/deadline |
| `hybrid` (v1 verify) | experimental | Round 9: ≈ rules on small models |
| full `openai_compatible` / `ollama` | experimental | can raise action_f1; collapses decision_recall on small models |
| `allow_cloud` | **`false`** | never default; opt-in + API key only |
| Active sealed probe | **probe-v6 (`n6*`)** | v4/v5 burned |

Unchanged from ADR 0012/0003: no secrets in repo; loopback-only without `allow_cloud`.

## Customer decisions (open)

1. **Enable local LLM by default in portable builds?**  
   Recommendation: **no** — keep `none`; document one-click Ollama + `hybrid_v2` in runbook.
2. **Allow cloud protocol LLM (GigaChat / remote OpenAI-compat) in production config templates?**  
   Recommendation: **opt-in only** (`allow_cloud=true` + env key); never pre-enabled.
3. **Ship Qwen2.5-3B vs 1.5B as the documented local model?**  
   Recommendation: document **3B Q4** as preferred when ≥8 GiB free; 1.5B as minimum smoke.
4. **Treat sealed probe-v6 ~1.0 action_f1 as “protocol solved”?**  
   Recommendation: **no** — cite before/after and keep v6 as regression gate; next sealed bank if further extractor work.

## Consequences

- **Good:** Single ADR for baseline + defaults + open customer questions.
- **Good:** Contaminated v4 0.83 deadline no longer the headline.
- **Neutral:** hybrid_v2 remains opt-in until LLM benches on v5+v6 show clear win without validation regression.

## More Information

- ADR 0012 (rules vs hybrid default sketch); ADR 0013 (v5 after ITN contamination).
- Morning checklist: [`docs/morning-checklist-ru.md`](../morning-checklist-ru.md) §3.
