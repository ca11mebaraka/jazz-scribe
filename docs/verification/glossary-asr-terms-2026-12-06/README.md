# Glossary / jargon term effect (2026-12-06)

## Setup

- Corpus: `evals/glossary/asr-term-phrases.jsonl` — **n=70** meeting-like RU lines with IT/business anglicisms (деплой, спринт, бэклог, Kubernetes, SLA, …).
- `speak` / `asr_like_hyp`: phonetic / loan forms that expanded packs know.
- `ref` / `terms`: pack canons (desired transcript after polish).
- Modes: `raw` | `default_glossary` (~30 DEFAULT_TERM_GLOSSARY) | `packs_exact` | `packs_fuzzy` (`config/glossaries/manifest.toml`).
- Sidecars: `explain-sample.json`, `suggest.json`.

## Track A — ASR-like hyps (primary)

Phonetic speak text treated as post-ASR hypothesis. Measures what glossary polish can recover when ASR leaves loan/letter-spellings.

| mode | term-accuracy | hits | WER |
|------|---------------|------|-----|
| raw | 2.6% | 2/78 | 0.5798 |
| default_glossary | 9.0% | 7/78 | 0.5631 |
| packs_exact | 100.0% | 78/78 | 0.0000 |
| packs_fuzzy | 100.0% | 78/78 | 0.0064 |

- **Δ term-acc packs − default: +91.0%**
- **Δ WER packs − default: -0.5631** (lower is better)

Note: `ref` is the canon transcript packs target; packs_exact WER≈0 means full recovery of those canons from the phonetic hyps — not a claim about live ASR acoustics.

## Track B — espeak-ng → GigaAM (honesty)

Local TTS (`EspeakNgProvider`, voice=ru, -s 150) → GigaAM `v2_rnnt`. Robotic TTS does **not** produce usable jargon audio for this engine: hyps are mostly empty / `аа` / unrelated words. Glossary polish cannot invent terms that ASR never emitted.

| mode | term-accuracy | hits | WER |
|------|---------------|------|-----|
| raw | 0.0% | 0/78 | 0.8950 |
| default_glossary | 0.0% | 0/78 | 0.8950 |
| packs_exact | 0.0% | 0/78 | 0.8950 |
| packs_fuzzy | 0.0% | 0/78 | 0.8950 |

SOVA RuDevices everyday speech has almost no IT jargon, so it is not a term-recall corpus here — only a **regression gate**. Customer-facing sealed/dev table: [`glossary-packs-default-decision-2026-12-06.md`](../glossary-packs-default-decision-2026-12-06.md).

## SOVA WER gate — polish-off, sealed/dev (pin 0.052)

Source: `docs/verification/sova-asr-hillclimb-2026-12-05/sova-gigaam-polish-off/selftest-report.json` (n=160). Splits: `…/robustness/splits.json` (dev 80 / sealed 80).

| split | mode | WER | pack term-acc |
|-------|------|-----|---------------|
| dev | raw | 0.157637 | 1/1 |
| | default_glossary | 0.135619 | 1/1 |
| | packs_exact | 0.135619 | 1/1 |
| | packs_fuzzy | 0.135619 | 1/1 |
| sealed | raw | 0.063990 | n/a (0 terms) |
| | default_glossary | 0.052606 | n/a |
| | packs_exact | 0.052606 | n/a |
| | packs_fuzzy | 0.052606 | n/a |

- Δ packs − default (dev / sealed): **+0.000000** (no worsen; 160/160 utt identical vs default)
- pin_ok (sealed ≤ pin+0.015): **True**

## Verdict / customer decision

- Expanded packs **raise jargon term-accuracy** by **~91pp** vs product default glossary on ASR-like hyps, with **no SOVA sealed/dev WER regression**.
- **Enable packs as product default? No.** Benefit is meeting/IT-domain; SOVA everyday speech has ~0 pack terms. Keep packs **opt-in** (`--asr-glossary-file` / env / project `glossary.toml`).
- Fuzzy: same term-acc as exact here; slight WER noise (0.0064) — keep fuzzy opt-in.
- Decision JSON: [`glossary-packs-default-decision-2026-12-06.json`](../glossary-packs-default-decision-2026-12-06.json).

## Reproduce

```bash
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py --skip-tts
# optional honesty TTS track (slow, currently uninformative for jargon):
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py
```
