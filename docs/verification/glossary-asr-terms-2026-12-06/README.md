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

SOVA RuDevices everyday speech has almost no IT jargon, so it is not a term-recall corpus here — only a **regression gate**.

## SOVA WER gate (pin 0.052)

Source: `docs/verification/sova-asr-hillclimb-2026-12-05/sova-gigaam-particle-kto-pochemu/selftest-report.json` (n=160). Re-polish stored hyps under the same modes:

| mode | WER |
|------|-----|
| raw | 0.05598 |
| default_glossary | 0.05598 |
| packs_exact | 0.05598 |
| packs_fuzzy | 0.05598 |

- Δ packs − default: **+0.000000** (no worsen)
- pin_ok (≤ pin+0.015): **True**
- Nightly watch pin 0.052 is unchanged; packs do not move SOVA WER on this sealed set.

## Verdict

- Expanded packs **raise jargon term-accuracy** by **~91pp** vs product default glossary on ASR-like hyps, with **no SOVA WER regression**.
- **Product change: none.** Packs stay **opt-in** (`--asr-glossary-file` / env → `config/glossaries/manifest.toml`), per `docs/design/jargon-sets-ru.md`. Gate would *allow* a default flip, but design keeps default narrow until operators choose otherwise.
- Fuzzy: same term-acc as exact here; slight WER noise (0.0064) — keep fuzzy opt-in.

## Reproduce

```bash
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py --skip-tts
# optional honesty TTS track (slow, currently uninformative for jargon):
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py
```
