# Eval loop dashboard

- Generated: `2026-12-11T13:09:12Z`
- Evals dir: `evals (example fixture)`
- History schemas seen: `[1, 2]`
- Skipped lines: **2**
- Runs: **5** (measured=2, synthetic=3, unknown=0)

## State

- target_tier: **0**
- streak_pass: 1/3
- last_run_id: `evals-1796491577`
- asr_profile: `balanced`

## Runs

| run_id | mode | quality | tier | pass | mean_wer | mean_rtf | jev | report |
|--------|------|---------|------|------|----------|----------|-----|--------|
| `evals-legacy-1` | `offline-loop` | **synthetic** | 0 | True | 0 | — | — | — |
| `evals-schema2-syn` | `smoke` | **synthetic** | 0 | True | 0 | 0* | skip | — |
| `evals-measured-a` | `offline-loop` | **measured** | 1 | True | 0.1 | 0.4 | pass=True | — |
| `evals-measured-b` | `offline-loop` | **measured** | 1 | False | 0.18 | 0.55 | pass=False | — |
| `<script>xss</script>` | `smoke` | **synthetic** | 0 | True | 0 | — | — | — |

\* RTF on synthetic/unknown runs is not a measured ASR speed claim.

## Regressions

- `evals-measured-b` vs `evals-measured-a`:
  - mean_wer +0.0800 vs previous run evals-measured-a (tol 0.05)
  - mean_rtf +37.5% vs previous measured run evals-measured-a (warn >25%)

## Jev

| run_id | skipped | pass | cases | model |
|--------|---------|------|-------|-------|
| `evals-schema2-syn` | True | None | 0 | `None` |
| `evals-measured-a` | False | True | 2 | `gpt-test` |
| `evals-measured-b` | False | False | 2 | `gpt-test` |

## Notes

- HTML twin: [`index.html`](index.html) (self-contained, no CDN).
- WER regression tol vs previous same mode/perfect_hyp: `0.05`.
- RTF warn only for **measured** pairs (+25% rel).
