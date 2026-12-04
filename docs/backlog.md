# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.

Эпики: #2 M0 ✓ · #3 M1 · #4 live join (report) · #6 M2 ✓ · #8 M3 ✓ · #10 ASR+bridge ✓ · #11 M4 ✓ · #14 M5 ✓

## Board

### Done
| ID | Notes |
|----|-------|
| M0–M5 | Merged #5 #7 #9 #12 #13 #15 |
| #10 ASR+bridge | Merged #12 |
| #11 M4 packaging | Merged #13 |
| #14 M5 harden | Merged #15 |
| #4 live join (partial) | Report `docs/verification/live-join-report-2026-12-04.md` — join OK; PCM silence follow-up |

### In progress
| ID | Task | Notes |
|----|------|-------|
| — | — | — |

### Ready
| ID | Task | Notes |
|----|------|-------|
| #16 | Headless PCM silence | Fix: ignore Playwright `--mute-audio` |
| #17 | Two-speaker PCM retest | After #16 live |
| #18 | SDK bot flag | Disclosure name; no createSdkToken bot API |

### Backlog
| ID | Task |
|----|------|
| — | Electron UX / Authenticode (needs customer cert) |

## Customer blockers
| Item | Status |
|------|--------|
| Test room + password | Provided for live check (session env / Secrets only) |
| `JAZZ_SDK_KEY` | Present on agent VM (length-only in logs) |
| Headless non-silent PCM | Open — blocks live ASR acceptance |
