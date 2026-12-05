# Glossary FP + fuzzy ROC (2026-12-06)

Strict neutral chars: **4988** (SOVA CC BY 4.0 refs + Pushkin PD + smoke/noise).
Strict hits (all packs): **2** (expect 0, or explainable product terms in smoke).

## Recommended fuzzy

- max_distance = **1**
- min_token_len = **5**
- use_translit = **True**
- ROC best row: `{"max_distance": 1, "min_token_len": 5, "use_translit": true, "tp_fixed": 185, "tp_rate": 0.7708, "fp_neutral": 0, "score": 0.7708}`

## Per pack (strict)

| Pack | entries | exact FP | fuzzy FP | golden exact (jargon OK) |
|------|--------:|---------:|---------:|-------------------------:|
| `00-core.toml` | 13 | 1 | 0 | 0 |
| `10-it-infra.toml` | 92 | 0 | 0 | 3 |
| `15-loan-inflections.toml` | 15 | 0 | 0 | 4 |
| `20-dev.toml` | 81 | 0 | 0 | 1 |
| `25-tools-services.toml` | 94 | 0 | 0 | 0 |
| `30-data-ml.toml` | 58 | 0 | 0 | 0 |
| `40-agile.toml` | 53 | 0 | 0 | 7 |
| `50-product.toml` | 49 | 0 | 0 | 0 |
| `60-finance.toml` | 51 | 0 | 0 | 0 |
| `65-legal.toml` | 53 | 0 | 0 | 1 |
| `70-sber-jazz.toml` | 39 | 1 | 0 | 0 |
| `80-roles.toml` | 38 | 0 | 0 | 0 |
| `90-anglicisms.toml` | 25 | 0 | 0 | 5 |
| `95-abbr-spelled.toml` | 68 | 0 | 0 | 0 |
| `99-numbers-units.toml` | 24 | 0 | 0 | 0 |

## Strict hit list

- `00-core.toml`/exact: `салют джаз` → `СалютДжаз` — йте решение по интеграции с Салют Джаз. Ответственный — Иван Петро
- `70-sber-jazz.toml`/exact: `салют джаз` → `СалютДжаз` — йте решение по интеграции с Салют Джаз. Ответственный — Иван Петро
