# Glossary packs: включать ли по умолчанию (2026-12-06)

Данные для решения заказчика после раунда 3 глоссария. Измерение offline: re-polish сохранённых hyp, без смены ASR decode / bridge / protocol.

## CI tip main

- Tip `62782aa` (docs duty poll): Lint / pwsh / Test py3.13 зелёные; полный suite на предшествующем tip `cdf7079` — **все success** (в т.ч. после фикса `gigaam_engine`).
- Падение Test из‑за `ImportError _CHUNK_SAMPLES` на jargon SHA `4a63066` снято ASR-воркером до `cdf7079`.

## Setup

| Track | Source | n |
|-------|--------|---|
| SOVA polish-off hyps | `docs/verification/sova-asr-hillclimb-2026-12-05/sova-gigaam-polish-off/selftest-report.json` | 160 |
| SOVA splits | `…/robustness/splits.json` | **dev 80 / sealed 80** |
| Jargon phrases | `evals/glossary/asr-term-phrases.jsonl` | 70 (78 term tokens) |
| Modes | `raw` \| `default_glossary` (~30 product terms) \| `packs_exact` \| `packs_fuzzy` (`config/glossaries/manifest.toml`) | |

Reproduce:

```bash
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py --skip-tts
# → docs/verification/glossary-asr-terms-YYYY-MM-DD/summary.json
```

## 1. SOVA RuDevices — WER (с паком / без)

Hyps из **polish-off** baseline; re-polish под четыре режима. Packs vs product default: **байт-в-байт одинаковый** текст на всех 160 utt (0 per-utt WER delta).

| Split | mode | WER | term-acc (pack canons in ref) |
|-------|------|-----|-------------------------------|
| **dev** n=80 | raw | 0.157637 | 1/1 |
| | default_glossary | **0.135619** | 1/1 |
| | packs_exact | **0.135619** | 1/1 |
| | packs_fuzzy | **0.135619** | 1/1 |
| **sealed** n=80 | raw | 0.063990 | 0/0 (n/a) |
| | default_glossary | **0.052606** | n/a |
| | packs_exact | **0.052606** | n/a |
| | packs_fuzzy | **0.052606** | n/a |

- **Δ WER packs − default (dev): +0.000000**
- **Δ WER packs − default (sealed): +0.000000**
- Sealed pin watch 0.052 ±0.015: **ok**
- Pack-term support в refs: **1** на всём SOVA (dev), **0** на sealed — бытовая речь не измеряет jargon term-recall.

Выигрыш `default` vs `raw` на SOVA — в основном **numbers polish**, не расширенные паки.

## 2. Жаргонные фразы — WER + доля верных терминов

ASR-like hyps (`speak` / phonetic loan как post-ASR). Полные таблицы: [`glossary-asr-terms-2026-12-06/`](glossary-asr-terms-2026-12-06/README.md).

| mode | term-accuracy | hits | WER |
|------|---------------|------|-----|
| raw | 2.6% | 2/78 | 0.5798 |
| default_glossary | 9.0% | 7/78 | 0.5631 |
| **packs_exact** | **100%** | **78/78** | **0.0000** |
| packs_fuzzy | 100% | 78/78 | 0.0064 |

- **Δ term-acc packs − default: +91.0 pp**
- **Δ WER packs − default: −0.5631** (ниже = лучше)
- Fuzzy: тот же term-acc, лёгкий шум WER → оставить opt-in.

## 3. Решение заказчику

| Вопрос | Ответ |
|--------|--------|
| Ломают ли паки sealed SOVA? | **Нет** (ΔWER = 0; pin ok) |
| Дают ли паки пользу на бытовой SOVA? | **Нет** (терминов пака в refs ≈ 0) |
| Дают ли паки пользу на meeting/IT жаргоне? | **Да** (+91 pp term-acc на ASR-like) |
| **Включать паки по умолчанию в продукт?** | **Нет** |

**Рекомендация: оставить expanded packs opt-in** (`--asr-glossary-file` / `JAZZ_SCRIBE_*_GLOSSARY` → `config/glossaries/manifest.toml`). Узкий `DEFAULT_TERM_GLOSSARY` остаётся product default.

Почему не flip default, хотя technical gate «можно»:

1. Выгода **доменно-специфична** (совещания / IT); на sealed everyday speech эффекта нет.
2. Дизайн [`docs/design/jargon-sets-ru.md`](../design/jargon-sets-ru.md) держит широкий словарь opt-in до явного выбора оператора.
3. Fuzzy и крупные паки — отдельный риск FP на чужих доменах; exact на SOVA здесь нейтрален, но default должен оставаться узким.

**Когда включать:** профили meeting/IT / per-project `glossary.toml` / CLI file — да; глобальный product default — нет, пока нет отдельного meeting-speech sealed корпуса с jargon terms.

## Artifacts

- Summary JSON: [`glossary-asr-terms-2026-12-06/summary.json`](glossary-asr-terms-2026-12-06/summary.json)
- This decision note: `glossary-packs-default-decision-2026-12-06.md`
- Measure script: `scripts/measure_glossary_asr_terms.py`
