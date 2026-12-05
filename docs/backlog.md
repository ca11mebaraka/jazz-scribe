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
| #22 RU ASR quality | Merged #26 |
| #23 LLM protocol quality | Merged #25 |
| #27 turbo ASR profiles | Merged #28; tag v0.1.1 |
| #29 cmd trailing-slash | Merged #30; tag v0.1.2 |
| #31 live one-command | Merged #32; tag v0.1.3 |
| #33 portable ASR zip | Merged #34; tag v0.1.4; console UTF-8 #35 → v0.1.5 |
| Whisper incomplete download | Merged #37; tag v0.1.6 |
| Ingest Ctrl+C disconnect noise | #38 → tag v0.1.7 |
| v0.1.0 prep | Release docs/security/CI alignment for tag and portable zip |

### In progress
| ID | Task | Notes |
|----|------|-------|
| — | — | — |

### Ready
| ID | Task | Notes |
|----|------|-------|
| — | Extractive protocol drops later short utterances | Win live v0.1.6: 2nd replica «5, 6, 7, 8, 9, 10» missing from summary; evaluate include-all for short meetings |
| — | run_meta.json: utterance latency + peak RAM on Windows | Add if cheap after live |
| — | Windows: two simultaneous speakers | Not verified yet |
| — | Windows LLM: portable Ollama (no admin) + GigaChat | Not verified yet |
| — | RU WER / multi-speaker live with 2 remote ids | Optional follow-up after synthetic baseline |

### Backlog
| ID | Task |
|----|------|
| — | Electron UX / Authenticode (needs customer cert) |
| #1 | Housekeeping: stale placeholder issue `test-permissions` — triage/close separately |

## Customer blockers
| Item | Status |
|------|--------|
| Test room + password | Provided for live check (session env / Secrets only) |
| `JAZZ_SDK_KEY` | Present on agent VM (length-only in logs) |
| Headless non-silent PCM | Fixed (#20) |
| Real ASR live transcript | Done (#21) |
| Release tag `v0.1.0` | Ready after merge of #24, green CI on `main`, and successful release workflow |
| Release tag `v0.1.1` | After merge of #27 (turbo profiles), green CI on `main`, then tag + release workflow |
