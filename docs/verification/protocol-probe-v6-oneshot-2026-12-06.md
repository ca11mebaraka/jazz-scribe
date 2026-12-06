# Probe-v6 one-shot — general commitment/EN fixes

## Метод

1. Phrases sealed beforehand: [`protocol-probe-v6-phrases-sealed-2026-12-06.md`](protocol-probe-v6-phrases-sealed-2026-12-06.md)
2. Seed `n601`–`n612`; burn `n5*` (`burned_probe=v5`)
3. **Before** measure on tip extractive (post-ITN, pre-commitment expansion)
4. Apply *general* extractor/deadline rules (miss classes A–E; no `n5*`/`n6*` branches)
5. **After** measure on the same sealed fixtures

## Честные цифры (rules)

| Bank | Phase | action_f1 | deadline_acc | decision_recall |
|---|---|---:|---:|---:|
| **probe-v6 sealed** | before | **0.33** | 1.00\* | 1.00 |
| **probe-v6 sealed** | after | **1.00** | **0.95** | 1.00 |
| probe-v5 (burned) | before | 0.36 | 0.625 | 1.00 |
| probe-v5 (burned) | after | **0.90** | 0.67 | 1.00 |

\*before-v6 deadline_acc≈1.0 только по немногочисленным найденным actions; большинство кейсов не давали action → deadline не считался.

JSON: [`protocol-probe-v6-before-after-2026-12-06.json`](protocol-probe-v6-before-after-2026-12-06.json).

## Вывод

Общие commitment/EN-правки **обобщаются**: sealed v6 0.33→1.0 action_f1; burned v5 тоже 0.36→0.90.
Deadline ITN на v5 почти не вырос (~0.63→0.67) — потолок там всё ещё в датах/формулировках, не только в глаголах.

Validation floors: без изменений (published validation ≥0.98).
