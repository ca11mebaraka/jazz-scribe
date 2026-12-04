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
| #4 live join | Report + #19 |
| #16 Headless PCM silence | Merged #20 |
| #17 Two-speaker PCM retest | Closed after live-pcm-fix-1 |
| #18 SDK bot flag | Documented limitation (disclosure + local `bot: true`); SDK `sdkBot` null |

### In progress
| ID | Task | Notes |
|----|------|-------|
| #23 | LLM итоги протокола: local CPU + валидация + fallback | In progress: prompts/schema/tests + local Ollama verification |
| #22 | RU ASR quality benchmark + profiles | FW small/medium/turbo + GigaAM portable, WER/RTF/RSS report |

### Ready
| ID | Task | Notes |
|----|------|-------|
| — | RU WER / multi-speaker live with 2 remote ids | After #22 synthetic baseline; optional open corpus |

### Backlog
| ID | Task |
|----|------|
| — | Electron UX / Authenticode (needs customer cert) |

## Customer blockers
| Item | Status |
|------|--------|
| Test room + password | Provided for live check (session env / Secrets only) |
| `JAZZ_SDK_KEY` | Present on agent VM (length-only in logs) |
| Headless non-silent PCM | Fixed (#20) |
| Real ASR live transcript | Done (#21) |
