# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.

Эпики: #2 M0 ✓ · #3 M1 · #4 live join (report) · #6 M2 ✓ · #8 M3 ✓ · #10 ASR+bridge ✓ · #11 M4 ✓ · #14 M5 ✓ · **#61 чат+команды** · **#71 самотест**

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
| Whisper incomplete download | #47 / Merged #37; tag v0.1.6 |
| Ingest Ctrl+C disconnect noise | #48 / #38 → tag v0.1.7 |
| Whisper silence hallucinations | #49 / #39 → tag v0.1.8 |
| Session folders + extractive coverage | #50 / #40 → tag v0.1.8 |
| Field test Windows v0.1.7 (Николай/Антон) | #51 (captions OK; hallucination + session mix → v0.1.8) |
| Portable ASR zip / cp1252 / launcher trail | #45 / #46 / #44 |
| v0.1.0 prep | Release docs/security/CI alignment for tag and portable zip |
| [#62](https://github.com/ca11mebaraka/jazz-scribe/issues/62) | Spike SDK text chat — **go** via `chatPlugin`; report [`chat-spike-result-ru.md`](design/chat-spike-result-ru.md) |
| [#63](https://github.com/ca11mebaraka/jazz-scribe/issues/63) | IPC v1.1 duplex control — merged [#83](https://github.com/ca11mebaraka/jazz-scribe/pull/83) |
| [#64](https://github.com/ca11mebaraka/jazz-scribe/issues/64) | chat.jsonl / chat.md — merged [#85](https://github.com/ca11mebaraka/jazz-scribe/pull/85) |
| [#65](https://github.com/ca11mebaraka/jazz-scribe/issues/65) | `/scribe` parser + ACL — merged [#91](https://github.com/ca11mebaraka/jazz-scribe/pull/91) |
| [#66](https://github.com/ca11mebaraka/jazz-scribe/issues/66) | Pause/resume PCM gate — merged [#92](https://github.com/ca11mebaraka/jazz-scribe/pull/92) |
| [#67](https://github.com/ca11mebaraka/jazz-scribe/issues/67) | Leave/status + bot replies + chatPlugin — merged [#93](https://github.com/ca11mebaraka/jazz-scribe/pull/93) |
| [#68](https://github.com/ca11mebaraka/jazz-scribe/issues/68) | Docs: privacy / runbook / user-guide — this PR [#95](https://github.com/ca11mebaraka/jazz-scribe/pull/95) |
| [#72](https://github.com/ca11mebaraka/jazz-scribe/issues/72) | Spike selftest audio publish — **go** via `MediaStreamDestination` → `setUserAudioInput`; report [`selftest-spike-result-ru.md`](design/selftest-spike-result-ru.md) |
| [#74](https://github.com/ca11mebaraka/jazz-scribe/issues/74) | Selftest TTS + corpus fixtures — merged #84 |
| [#75](https://github.com/ca11mebaraka/jazz-scribe/issues/75) | Selftest offline WER/CER scorer — merged #88 |
| [#73](https://github.com/ca11mebaraka/jazz-scribe/issues/73) | Selftest dual-join harness — merged #90 |
| [#76](https://github.com/ca11mebaraka/jazz-scribe/issues/76)–[#80](https://github.com/ca11mebaraka/jazz-scribe/issues/80) | Live selftest + latency/loss + attribution + CI/privacy — merged [#94](https://github.com/ca11mebaraka/jazz-scribe/pull/94) |
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | Eval loop A–E + Jev wave 1; релиз **v0.1.17**; baseline T0–T2 offline (`docs/verification/evals-baseline-0.1.17-ru.md`); roadmap качества ASR [`docs/design/asr-quality-roadmap-ru.md`](design/asr-quality-roadmap-ru.md) + candidates [`docs/verification/asr-quality-candidates-2026-12-05/`](verification/asr-quality-candidates-2026-12-05/) |
| [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) | Jev design + protocol judge (`evals loop --jev`) |

### In progress
| ID | Task | Notes |
|----|------|-------|
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | Epic: чат встречи и команды протоколисту | Шаги #63–#68 + ACL `.env` / `OPERATORS=*` — релиз **v0.1.11** |
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) / [#81](https://github.com/ca11mebaraka/jazz-scribe/issues/81) | Epic + дизайн самотеста (спикер/протоколист) | Шаги #73–#80 на main [#94](https://github.com/ca11mebaraka/jazz-scribe/pull/94); общий релиз с #61 |

### Ready
| ID | Task | Notes |
|----|------|-------|
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | run_meta.json: utterance latency + peak RAM on Windows | Partial in v0.1.9 (median_rtf / queue_lag / lost_seconds / cpu_threads); peak RAM still open |
| [#53](https://github.com/ca11mebaraka/jazz-scribe/issues/53) | Windows LLM: portable Ollama (no admin) + GigaChat | Not verified yet |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local participant bot flag still null | Follow-up to #18 |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | Real ASR latency measurements on Windows | Field metrics |
| [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) | Replace ScriptProcessor with AudioWorklet | Bridge browser capture |
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | ASR lag RTF~4.8 / fast≠small / missing track | Fixed in v0.1.9 PR |

### Backlog
| ID | Task |
|----|------|
| — | Electron UX / Authenticode (needs customer cert) |
| [#1](https://github.com/ca11mebaraka/jazz-scribe/issues/1) | Housekeeping: stale placeholder issue `test-permissions` — triage/close separately |
| [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42) [#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43) | Permission probes (create OK; close/comment 403) — owner please close |
| [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58) | Sync backlog.md with Issues #44–#56 — superseded by later backlog PRs; owner may close |

### Tracker process
- Tracker = **GitHub Issues** + this file.
- Agent token can **create** issues, but **cannot comment or close** (GitHub App 403). Owner closes `[DONE]` issues.
- Going forward: open an issue **before** each PR; put the merge summary in the issue body (or owner comments on merge).

## Customer blockers
| Item | Status |
|------|--------|
| Test room + password | Provided for live check (session env / Secrets only) |
| `JAZZ_SDK_KEY` | Present on agent VM (length-only in logs) |
| Headless non-silent PCM | Fixed (#20) |
| Real ASR live transcript | Done (#21) |
| Release tag `v0.1.0` | Ready after merge of #24, green CI on `main`, and successful release workflow |
| Release tag `v0.1.1` | After merge of #27 (turbo profiles), green CI on `main`, then tag + release workflow |
| SDK text chat API | **Go** — `chatPlugin`/`getChatService` (#62); product path in #63–#67; customer UI-room optional |
| Selftest room | Временная через SDK `createRoom` (#71/#72); UI-room заказчика не требуется |
| Selftest audio publish | **Go** — MediaStreamDestination → `setUserAudioInput` (#72); fake-device не нужен |
