---
status: accepted
date: 2026-12-06
accepted: 2026-12-06
deciders:
  - Protocol / night QA (Round 9)
  - ADR 0003 LLM provider layer (supersedes default wording only)
consulted:
  - Coordinator
---

# ADR 0012: Protocol default — rules without endpoint, hybrid when local LLM is up

## Context and Problem Statement

Honest extractive on sealed probe-v4 is ~0.56 action_f1 / ~0.17 deadline_acc — rule ceiling is near. Round 8 added real Ollama/OpenAI-compat providers and hybrid (rules → LLM verify). Round 9 measured a **local** Qwen2.5-1.5B-Instruct Q4_K_M via llama.cpp OpenAI-compat (`127.0.0.1:11434/v1`) on this VM (weights not in git).

We need a product default that:

- keeps CI/offline green without a model;
- does not send meeting text to the cloud by default;
- prefers hybrid over pure LLM when a local endpoint exists.

## Decision Drivers

- ADR 0003: local-first; `allow_cloud=false` by default.
- Published validation floors must stay green.
- Honest probe must not be “fixed” by weakening floors.
- 1.5B CPU latency ~20–30 s/call; full probe suite ~4–5 min.

## Considered Options

1. **Always `none` (extractive)** — simplest; ignores local LLM gains.
2. **Always `openai_compatible` / full LLM** — best action_f1 on probe in Round 9, but **destroys decision_recall** and hurts validation.
3. **`none` if no endpoint; `hybrid` if local endpoint responds** — preserves decisions; opt-in quality path.
4. **Auto-cloud** — rejected (privacy / ADR 0003).

## Decision Outcome

**Chosen: option 3.**

| Situation | Default `llm.provider` |
|---|---|
| No local endpoint / CI / offline | `none` (extractive rules) |
| Local Ollama or llama.cpp OpenAI-compat on loopback | recommend `hybrid` |
| Remote / cloud | only with `allow_cloud=true` + API key env — **never** default |

### Round 9 honest numbers (Qwen2.5-1.5B-Instruct Q4_K_M, CPU)

Server RSS ~3.7–5.0 GiB; ~20–40 s/вызов; child process of eval ~24–26 MiB.

| Mode | Split | action_f1 | deadline_acc | decision_recall | wall |
|---|---|---:|---:|---:|---:|
| rules (`none`) | probe-v4 | **0.56** | **0.17** | **0.92** | 0.1 s |
| full LLM | probe-v4 | **0.81** | 0.22 | **0.42** | 263 s |
| hybrid | probe-v4 | 0.56 | 0.17 | 0.92 | 295 s |
| rules | validation | 0.98 | 1.00 | 1.00 | 0.1 s |
| full LLM | validation | 0.75 | 0.79 | 0.70 | 266 s |
| hybrid | validation | 0.98 | 1.00 | 1.00 | 301 s |
| rules | `dev` (60) | 0.91 | 0.86 | 1.00 | 0.3 s |
| full LLM | `dev_hard_ci` (20) | 0.61 | 0.43 | 0.40 | 2304 s (full `--split=dev`) |
| hybrid | `dev_hard_ci` (20) | 1.00 | 0.97 | 0.95 | 4201 s (full `--split=dev`) |

Artifact: [`docs/verification/protocol-llm-hybrid-round9-2026-12-06.json`](../verification/protocol-llm-hybrid-round9-2026-12-06.json).

### Consequences

- **Good:** CI stays extractive-default; cloud stays opt-in; hybrid does not regress validation on 1.5B.
- **Good:** Full LLM’s action_f1 gain is documented as experimental, not product default.
- **Bad:** 1.5B hybrid verify did **not** beat rules on probe — need ≥3B or better verify prompts before claiming hybrid wins.
- **Neutral:** Operators enable hybrid manually after `eval_protocol_llm.py` smoke.

## Morning follow-up (operator)

See [`docs/runbook/llm-local.md`](../runbook/llm-local.md) §7–8 and the Round 9 section in the night protocol report. Prefer **Qwen2.5-3B-Instruct Q4** if RAM ≥8 GiB free; expect ~2× latency vs 1.5B.

## More Information

- Supersedes default wording in ADR 0003 table only; provider interface unchanged.
- Related: Round 8 hybrid/providers; sealed probe-v4.
- **Update 2026-12-06:** probe-v4 deadline 0.83 after `db6cbb6` is **contaminated**;
  sealed honest holdout is **probe-v5** (deadline_acc **0.625** after the same merge) —
  see [ADR 0013](0013-probe-v5-sealed-after-itn-contamination.md).
