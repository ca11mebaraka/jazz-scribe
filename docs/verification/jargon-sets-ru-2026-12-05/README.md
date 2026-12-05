# Jargon sets replay (text-only)

Entries: **557**, variants: **1282**.
Default product polish **unchanged** (packs opt-in).

## Golden replay (asr-polish-0.1.19 before hyps)

| Corpus | default | expanded | expanded+fuzzy |
|--------|--------:|---------:|---------------:|
| `smoke_ru` | 0.0000 | 0.0000 | 0.0000 |
| `meeting_ru` | 0.0747 | 0.0747 | 0.0747 |
| `hard_terms_ru` | 1.1828 | 1.1828 | 1.1828 |

## SOVA hyp re-polish (false-positive check)

| Source | as stored | default | expanded | expanded+fuzzy |
|--------|----------:|--------:|---------:|---------------:|
| `sova-gigaam-v2-rnnt` | 0.1064 | 0.1064 | 0.1064 | 0.1064 |
| `sova-fw-medium` | 0.3775 | 0.3775 | 0.3775 | 0.3775 |

## Eval replace-pairs

- positive hit rate: 1.0
- negative unchanged: 1.0

Promote expanded packs to default only if SOVA WER does not rise and golden hard_terms improves.
