---
status: accepted
date: 2026-12-06
accepted: 2026-12-06
deciders:
  - Protocol / night QA
consulted:
  - Coordinator
---

# ADR 0013: Probe-v5 sealed after ITN contaminated probe-v4

## Context and Problem Statement

Merge `db6cbb6` improved oral deadline / ITN handling. Published bench claimed
probe-v4 deadline_acc **0.17→0.83**, but protocol deadline fixes were developed
with visibility into probe-v4 cases (`n401`/`n402`/`n403`/`n412`). That bank is
**no longer a sealed holdout**.

We need an independent sealed probe and an honest before/after measurement so
product claims about generalization are not inflated.

## Decision Drivers

- Sealed probes must be written before measuring / without reading the tuned rules.
- Contaminated probes move to hard-dev (`burned_probe`) like v2/v3.
- Do not tune extractive rules to the new sealed bank in the same round.
- Prefer worktree before/after on the same fixtures.

## Considered Options

1. Keep quoting probe-v4 0.83 as the honest number — rejected (contamination).
2. Re-seal a new probe-v5, burn v4, measure before (`82e5bb3`) / after (`db6cbb6`) — chosen.
3. Immediately retune rules to v5 — rejected (would burn the new seal).

## Decision Outcome

**Chosen: option 2.**

| Bank | Status |
|---|---|
| probe-v4 (`n4*`) | `burned_probe=v4` → hard-dev; report only as contaminated |
| probe-v5 (`n5*`) | **active sealed honest probe** |
| probe-v6 phrases | sealed for *next* general-fix round; not seeded yet |

### Honest numbers (extractive)

| Bank | Code | action_f1 | deadline_acc |
|---|---|---:|---:|
| v4 | before `82e5bb3` | 0.56 | 0.17 |
| v4 | after `db6cbb6` | 0.56 | **0.83** (contaminated) |
| v5 | before `82e5bb3` | 0.36 | 0.125 |
| v5 | after `db6cbb6` | 0.36 | **0.625** |

**Generalization:** deadline ITN partially transfers to v5 (0.125→0.625), far below
contaminated v4 0.83. action_f1 unchanged — commitment extraction remains the ceiling.

Evidence: [`docs/verification/protocol-probe-v5-oneshot-2026-12-06.md`](../verification/protocol-probe-v5-oneshot-2026-12-06.md),
[`protocol-probe-v5-before-after-2026-12-06.json`](../verification/protocol-probe-v5-before-after-2026-12-06.json).

### Consequences

- **Good:** Honest holdout restored; CI floors still use validation / `dev_hard_ci`.
- **Good:** Miss classes A–D documented; v6 phrases ready without overfitting.
- **Bad:** Cannot claim “deadline solved at 0.83” on sealed data.
- **Neutral:** Default protocol provider unchanged (`none` / ADR 0012).

## More Information

- Related: ADR 0012 defaults; Round 8–9 probe discipline; ITN merge `db6cbb6`.
