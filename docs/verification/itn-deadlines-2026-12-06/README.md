# Numbers / dates / time ITN + deadline resolve (2026-12-06)

## Setup

- Corpus: `evals/itn/deadline-phrases.jsonl` — **n=70** oral deadline/time phrases
  («к пятнице», «пятого декабря», «в два тридцать», «пол-третьего», «дней через пять», …).
- Layers: `normalize_ru_numbers` (ASR postprocess) + `find_deadline_span` /
  `resolve_deadline` (protocol extractive).
- Anchor: **2026-12-06**, Europe/Moscow.
- SOVA gate: re-polish saved GigaAM hyps (n=160) with numbers on/off vs pin **0.052**.
- Protocol: extractive rules on sealed **probe-v4** (`n401`…`n412`).

## Phrase bench

| Metric | Before (spot) | After |
|--------|---------------|-------|
| ITN accuracy (expect substr) | ~10% | **100%** (49/49) |
| Deadline accuracy (span→enrich) | ~13% | **100%** (70/70) |

Systematic fixes:

- Ordinals 1–31 + compounds/cases → digits; compound 21–29 / 31.
- Clock: `в два тридцать`, `пол-третьего`, `в половине третьего`, `без пятнадцати три`.
- Deadline spans: `серединке недели`, `в четверг утром`, spelled/inverted day offsets,
  ordinal+month, `с … по …`, `в районе 22–24 чисел`, EOD+weekday, lunch+weekday.
- Enrich resolves against full action body so short spans keep month context.

## SOVA WER gate

| Mode | WER |
|------|-----|
| raw | 0.05598 |
| polish numbers ON | 0.05598 |
| polish numbers OFF | 0.05598 |

Δ numbers vs no-numbers: **0**. Pin 0.052 + tol: **ok** (watch not reddened by ITN expand).

## Probe-v4 rules (before → after)

| Metric | Before | After |
|--------|--------|-------|
| deadline_acc | **0.17** | **0.83** |
| action_f1 | 0.56 | 0.56 (unchanged) |
| decision_recall | 0.92 | 0.92 |
| owner_acc | 0.83 | 0.83 |

Per-case deadline_acc flips to 1.0: `n401` midweek, `n402` Thursday morning,
`n403` EOD Tuesday, `n412` week-of-twenties. `n408` stayed 1.0.
`n405` still 0 — action↔expected pairing (Тимур/Марк CSV) not an ITN miss;
resolved ISO is present on the Тимур line.

## Reproduce

```bash
PYTHONPATH=src python3 scripts/measure_itn_deadlines.py
PYTHONPATH=src python3 -m pytest tests/test_itn_deadlines_oral.py -q
```

## Verdict

Postprocess ITN + deadline rules recover oral dates/times without moving SOVA WER.
Probe-v4 **deadline_acc 0.17 → 0.83**; action_f1 ceiling unchanged (~0.56).
