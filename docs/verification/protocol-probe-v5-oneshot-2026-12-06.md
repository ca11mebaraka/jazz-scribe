# Probe-v5 one-shot + before/after ITN (`db6cbb6`)

## Контекст

После merge `db6cbb6` (ITN/oral deadlines) **probe-v4** показал deadline_acc **0.17→0.83**,
но правки смотрели на `n401`/`n402`/`n403`/`n412` → v4 **больше не sealed**.

Сделан независимый **probe-v5** (`n501`…`n514`, якорь **2026-12-14 пн**):
фразы sealed *до* прогона и *без* чтения диффа `f4ee728` / ITN-правил.
`n4*` → hard-dev (`burned_probe=v4`). Правила под v5 **не подгоняли**.

## Честные цифры (rules / extractive)

| Fixtures | Code | action_f1 | deadline_acc | decision_recall |
|---|---|---:|---:|---:|
| probe-v4 (`n4*`) | before `82e5bb3` | 0.56 | **0.17** | 0.92 |
| probe-v4 (`n4*`) | after `db6cbb6` | 0.56 | **0.83** | 0.92 |
| probe-v5 (`n5*`) sealed | before `82e5bb3` | **0.36** | **0.125** | 1.00 |
| probe-v5 (`n5*`) sealed | after `db6cbb6` | **0.36** | **0.625** | 1.00 |

Метод: worktree на `82e5bb3` + overlay tip golden; after — tip `db6cbb6`.  
Артефакт JSON: [`protocol-probe-v5-before-after-2026-12-06.json`](protocol-probe-v5-before-after-2026-12-06.json).

## Вывод об обобщении

1. Подъём deadline на **загрязнённом v4 (→0.83) завышен** относительно независимого holdout.
2. На sealed **v5** тот же код даёт **0.125→0.625** — частичное обобщение ITN/сроков, не «0.83».
3. **action_f1 не вырос** (0.56 на v4; 0.36 на v5) — дыра в commitment-экстракции, не только в датах.
4. Массовые промахи v5 (классы A–D) → **probe-v6** phrases sealed
   ([`protocol-probe-v6-phrases-sealed-2026-12-06.md`](protocol-probe-v6-phrases-sealed-2026-12-06.md));
   seed/правки экстрактора — только *общие*, отдельным раундом.

## Классы промахов (after v5, без правок)

| Class | Суть | Примеры кейсов |
|---|---|---|
| A | Commitment-глаголы вне словаря / EN ship-draft → пустой action | n501, n505, n508, n510, n511, n513 |
| B | «к weekday» / «на след. неделе + weekday» не → ISO | n502, n503 |
| C | Коллективные/мягкие commitments, what≠expected | n506, n509 |
| D | FP «надо бы…» | n514 |

## Sealed banks

- v5 phrases: [`protocol-probe-v5-phrases-sealed-2026-12-06.md`](protocol-probe-v5-phrases-sealed-2026-12-06.md)
- v6 phrases (next): [`protocol-probe-v6-phrases-sealed-2026-12-06.md`](protocol-probe-v6-phrases-sealed-2026-12-06.md)
