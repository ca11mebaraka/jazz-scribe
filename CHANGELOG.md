# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Live resilience / night QA: RU operator errors with action hints (`errors_ru`); ASR worker crash recovery (`asr_error`); soft ASR queue overflow with drop-oldest + metrics; disk free-space check; bridge log rotation; safe WAV IO (empty/corrupt/unusual rate); `stress-sim` / **`long-meeting-sim`** / **`contention-sim`** / **`resilience-load`**; **language router** (RU↔EN); RSS plateau (VmRSS + cache release); mid-session ingest reconnect + track-ended re-attach; `/scribe` rate-limit + chat sanitize; live alerts (`JAZZ_ALERT_*`); SIGTERM/Ctrl+C → protocol; meeting `--resume`; selftest corpora `noise_ru` / `interruptions_ru` / `three_speakers_ru` / **`five_speakers_ru`**; Windows `--self-check`; **wave 5:** mock-SFU races, Node c8/lint/process guards, ASR timeout watchdog, auto deferred ASR + catch-up, `word_attribution_accuracy`. Report: [`docs/verification/qa-night-live-2026-12-06-ru.md`](docs/verification/qa-night-live-2026-12-06-ru.md).
- Protocol golden suite expanded to 16 synthetic scenarios (`testdata/protocol/golden/`) with expected labels; local judge `jazz_scribe.llm.golden_score`; night QA report [`docs/verification/qa-night-protocol-2026-12-06-ru.md`](docs/verification/qa-night-protocol-2026-12-06-ru.md).
- Protocol golden round 2: hard `h*` + held-out `ho*` splits, negative hallucination cases, `by_split` metrics, Jev stability artifact.
- Protocol golden round 3: +12 held-out genres, hard-dev `h09`/`h10`, error taxonomy + levers, ASR WER F1 curve, format/timestamps/sort checks, Jev latency stats with p95 tolerance (not flake).
- Protocol golden round 4: paraphrase `probe` anti-overfit, adversarial FP set, Moscow-anchored relative deadlines, ru/en latin names, 3h mid-decision retention, md/json/html export + snapshots.
- Protocol golden round 5: generalized deadline/owner rules, action cancel/status, suite metrics floors for CI; ZoneInfo→UTC+3 fallback without tzdata.
- Additional Jev protocol fixtures (owner/deadline, slips, empty brainstorm, ASR noise, retract, neg-empty).
- Opt-in RU jargon packs under [`config/glossaries/`](config/glossaries/) (manifest + categories; legal/tools/loan-inflections); FP/ROC gates; `jazz-scribe glossary suggest` (local-only); fuzzy helpers in `jazz_scribe.asr.glossary_packs`. **Not** product default — see [`docs/design/jargon-sets-ru.md`](docs/design/jargon-sets-ru.md).
- Windows updater: `scripts/update-jazz-scribe.cmd` / `.ps1` — download latest `jazz-scribe-*-win-x64.zip` from GitHub Releases with resume, size/SHA256 checks, preserve `models/`/`meetings/`/`logs/`/`runtime/browser`/`.env`; docs [`docs/runbook/update-windows-ru.md`](docs/runbook/update-windows-ru.md). Copied into portable zip under `scripts/`.
- Docs hub [`docs/README.md`](docs/README.md); architecture snapshot [`docs/architecture/README.md`](docs/architecture/README.md); CLI [`docs/cli-reference-ru.md`](docs/cli-reference-ru.md); troubleshooting [`docs/runbook/troubleshooting-ru.md`](docs/runbook/troubleshooting-ru.md).
- ADRs 0007–0011 (GigaAM RU/`auto`, polish, SOVA secondary gate, Jev judge, direct-push on PR 403); ADR-0002 superseded.

### Changed

- Extractive protocol builder: 1st-person commitments, weekday/relative deadlines, implicit assignees, dedupe; hedge/retract/multi-owner/ASR-soft levers; prompt rules for self-corrections / interruptions / ASR noise / retract / hedges.
- Architecture/C4/runbook/config/testing/CONTRIBUTING синхронизированы с кодом v0.1.21 (TCP IPC, GigaAM-first RU, Whisper `balanced→medium`).
- Bridge TCP reconnect failure and dual-join launch errors use Russian hints (antivirus / localhost / paths).
- `load-sim` gains `--async-asr` / `--measure-ram`; live Ctrl+C / window-close messaging clarified.

## [0.1.21] - 2026-12-05

### Changed

- Portable Windows zip installs **`[asr-gigaam]`** (CPU torch + gigaam) alongside Whisper so RU `asr=auto` actually selects GigaAM.
- Live **selftest** keeps `asr=auto` (no longer remaps `auto`/`mock` → `faster_whisper`); report records resolved engine/model (e.g. `gigaam/v2_rnnt`) and prints a clear fallback note if GigaAM is missing.
- Whisper fallback profile **`balanced` → `medium`** (SOVA: better WER than `large-v3-turbo`, less RAM); `quality` still maps to `large-v3-turbo`.
- `--self-check` reports `asr-gigaam`; release workflow verifies GigaAM import and `live --asr auto` dependency line.
- Docs/README/packaging: first-run GigaAM download ≈449 MiB, fallback messaging.

## [0.1.20] - 2026-12-05

### Added

- External eval corpus SOVA RuDevices (tier 5, real RU speech): `evals fetch-corpus sova`, manifest-only in git, audio in app-home cache; baseline + optional nightly step (HF network, non-blocking).
- GigaAM portable long-audio path: fixed ≤20 s chunks when utterance >25 s (no pyannote).

### Changed

- GigaAM profile model ids: `fast→v2_ctc`, `balanced/quality→v2_rnnt` (legacy `e2e_*` invalid in `gigaam` package).
- Default `live` ASR engine: **`auto`** — language `ru` prefers GigaAM when `[asr-gigaam]` is installed, else Whisper; non-RU prefers Whisper first.
- Offline selftest honors `--no-asr-polish`.
- Roadmap + SOVA baselines updated with real-speech measurements ([`sova-gigaam-candidates-2026-12-05`](docs/verification/sova-gigaam-candidates-2026-12-05/)).

### Fixed

- Live dual-join: pass absolute `SELFTEST_RESULT_JSON` and `mkdir` parent before write (Windows ENOENT under `bridge/meetings/…` when Node cwd is `bridge/`).
- Live utterance carve: search window lengths near ref size instead of always `n+2` (stopped empty s3 / false `attr=False` when concat WER was 0).

## [0.1.19] - 2026-12-05

### Added

- Post-ASR polish (default ON): RU number/date canonicalize + configurable IT/Jazz term glossary; `transcript.jsonl` keeps `raw_text` when it differs from polished `text`.
- CLI: `--no-asr-polish`, `--asr-glossary-file`; sample `config/asr_glossary.toml`.
- Scorer number/synonym canonicalize for fair WER; baseline `evals/baselines/balanced-t0-t2-0.1.19.json`; report [`docs/verification/asr-polish-0.1.19-ru.md`](docs/verification/asr-polish-0.1.19-ru.md).

## [0.1.18] - 2026-12-05

### Added

- Packaged espeak-ng WAV fixtures for `hard_terms_ru` (T2) and `fast_speech_ru` (T3); offline fixture selftest no longer falls back to silence on those corpora.
- Recalculated offline baseline T0–T2 (`docs/verification/evals-baseline-0.1.17-ru.md` / `evals/baselines/`).

## [0.1.17] - 2026-12-05

### Added

- Автономный цикл evals (эпик #108, PR A–E): дизайн, фикстуры tiers T0–T4, `evals loop` / `status` / `hillclimb`, history/report, анализ baseline + promote/rollback, one-lever hillclimb (offline).
- Опциональный Jev protocol judge на синтетических golden (`evals loop --jev`, Selectel `/aig/v1/decisions`, секрет `TYPESAFE_API_KEY`); CI smoke без облака.
- `evals loop --no-perfect-hyp` для offline-прогона с реальным ASR (fixture WAV + faster-whisper).

### Fixed (накоплено с 0.1.13–0.1.16, в релизе для операторов)

- Portable Windows: WinError 2 на pruned `esbuild`/`npx` — prebuilt host bundle + portable Node (0.1.13).
- Rename display name через ditox/`updateParticipantName` + префиксы в чате (0.1.14).
- Dual-join timeout / Chromium / dwell / configurable wall timeout (0.1.15).
- UTF-8 pipe drain + early result file при hang на leave (0.1.16).

## [0.1.16] - 2026-12-05

### Fixed

- Live dual-join on Windows: read Node pipes as binary and decode with `errors=replace` so a cp1251/Chromium byte (e.g. `0x93`) cannot kill the stderr reader and stall the child after `same_room`.
- Emit dual-join/spike JSON (and `SELFTEST_RESULT_JSON`) **before** leave/close; Python recovers that file on wall-clock timeout instead of only writing an empty-stdout infra envelope (customer v0.1.15 hang).
- Bounded leave + force-close stages after early emit; dual-join wrapper kills the spike child after a post-result grace so teardown hang does not burn the full timeout.

## [0.1.15] - 2026-12-05

### Fixed

- Live dual-join: catch `TimeoutExpired`, kill the Node/Chromium process tree, write stdout/stderr artifacts and print a tail + hint (exit 2) instead of a traceback.
- Portable Chromium: always pass `PLAYWRIGHT_CHROMIUM` / `CHROME_PATH` as Playwright `executablePath` (env alone was ignored); fail fast when Chromium is missing; remove `npx` fallback from dual-join wrapper.
- Bounded `page.evaluate` / page-ready timeouts with forced Chromium close; stage logs (`browser_launch`, `create_room`, `join_speaker`/`join_scribe`, audio inject).
- Selftest clears inherited `JAZZ_BRIDGE_DWELL_MS` (live default 900000) so dual-join never sits in sdk_session 15m dwell.
- Dual-join: no unhandled speaker rejection during room poll; Chromium launch timeout closes late browser; Ctrl+C kills process tree; live loads `.env` before timeout resolution.

### Changed

- Dual-join wall timeout is configurable via `--timeout` / `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S` (clamped 30–900s).

## [0.1.14] - 2026-12-05

### Fixed

- Mode markers in bot name: public `JazzRoom` has no `setUserName`/`updateParticipantName` — rename now goes through ditox room context + Next `$room.updateParticipantName`, join passes `withAnonymousJoin({ userName })`, and bot chat bodies get `🔴`/`⏸`/`⏹` prefixes as a fallback when the client freezes the sender label. Diagnostics: `display_name` request + `bridge_status` result in `events.jsonl` and console. Safe console print on Windows cp1252.

## [0.1.13] - 2026-12-05

### Fixed

- Portable Windows live selftest: do not invoke pruned `esbuild`/`npx.cmd` (WinError 2); ship/use prebuilt `selftest_audio_spike_host.esm.js`, resolve portable `runtime\node\node.exe`, and return exit 2 with a hint instead of a traceback. `--self-check` fails when the live host bundle/Node is missing.

## [0.1.12] - 2026-12-05

### Added

- Roster display name shows recording mode by default (`🔴` / `⏸` / `⏹`) via live SDK rename (`set_display_name`); disable with `JAZZ_SCRIBE_MODE_IN_NAME=0`.
- Live selftest corpus path: local/fixture TTS → path C playlist publish → remote PCM capture → Whisper ASR → WER/CER/attribution with stage timings and scaled timeout (`--corpus smoke_ru|meeting_ru|multi_speaker_ru`). Measured smoke_ru warm wall ≈76 s (see `docs/verification/selftest-live-smoke-2026-12-05/`).

## [0.1.11] - 2026-12-05

### Added

- Portable `/scribe` ACL via `.env`: `JAZZ_SCRIBE_OPERATORS=Николай` (and `OPERATOR_IDS` / `COMMAND_ALLOW`); `OPERATORS=*` / `COMMAND_ALLOW=any` for all participants (default off) with disclosure + console warning — leave still needs confirm.
- Denial reply hints how to enable operators when the whitelist is empty.

### Fixed

- Dedupe SDK `chat_message` echo in `events.jsonl` by `message_id` (bot self-replies).
- Do not ASR profile-downgrade after `left` / Ctrl+C while draining the queue.

## [0.1.10] - 2026-12-05

### Added

- Meeting chat + `/scribe` commands: IPC v1.1 duplex control, `chat.jsonl`/`chat.md`, ACL parser, pause/resume PCM gate, leave/status + chatPlugin live path, user-guide/privacy — #61/#63–#68 (PRs #83/#85/#91–#93/#95).
- Live selftest orchestrator (`jazz-scribe selftest --mode live`): dual-join path C → RMS/latency/loss report json/md — #76/#77.
- Multi-speaker attribution scoring on `multi_speaker_ru` corpus — #78.
- Privacy/testing disclosure for selftest roles; optional `Selftest live` workflow (skip without secrets) — #79/#80.
- Selftest dual-join harness: createRoom + two contexts + disclosure names (`jazz-scribe selftest-dual-join`) — #73.
- Spike #72: selftest speaker audio publish via WebAudio `MediaStreamDestination` → `setUserAudioInput` (go); probe scripts + [`docs/design/selftest-spike-result-ru.md`](docs/design/selftest-spike-result-ru.md).
- Selftest corpus fixtures (`smoke_ru` / `meeting_ru` / `multi_speaker_ru`) and local-first TTS providers (`silence` / `fixture` / `espeak-ng` / `piper`; cloud opt-in only) — #74.
- Offline selftest scorer: RU normalize, WER/CER, utterance align, speaker attribution, json/md reports, profile thresholds, baseline compare; CLI `jazz-scribe selftest --mode offline` — #75.

### Fixed

- Selftest live workflow: install Chromium via locked `playwright-core`; do not remap infra exit 2 to success when `JAZZ_SDK_KEY` is set (#97).

## [0.1.9] - 2026-12-05

### Fixed

- Live ASR: VAD utterance chunks (≈0.8–20 s) instead of fixed 2 s windows; async backlog queue so PCM is not silently lost while Whisper is busy.
- `WhisperModel(cpu_threads=physical_cores)`; lag downgrade `balanced→fast` now reloads **small** (not a label-only change on turbo).
- Bridge: `track_subscribed` logging + late-joiner attach/poll so second speakers (e.g. Anton) get an audio track when published.
- Thread-safe `MeetingStore` JSONL writers; ASR profile reload only on the worker thread; release previous Whisper weights before loading the next profile.
- Bridge attach: reserve capturer before await (no double AudioContext); purge local/bot from pending poll; `trackAdded` requires audio evidence.
- `finish()` stops new PCM before the ASR sentinel (late frames → `lost_audio_seconds`); async idle gaps no longer inflate `max_queue_lag`.
- Windows `physical_cpu_count` uses Win32 `NumberOfCores` (no SMT half-heuristic).

### Added

- `run_meta.json`: `median_rtf`, `max_queue_lag_seconds`, `lost_audio_seconds`, `cpu_threads` (#52).

## [0.1.8] - 2026-12-05

### Fixed

- Whisper silence hallucinations: expanded RU block-list/regex (субтитры, корректор, DimaTorzok, «Продолжение следует», …); low-energy / no_speech / avg_logprob gates; keep short real speech (e.g. «Угу»).
- Live sessions no longer share `meetings/live`: each run gets `meetings/<YYYY-MM-DD_HH-MM-SS>_<room>/` plus `meetings/LATEST`; `meetings list` / `purge` updated.
- Extractive protocol samples discussion/summary across the whole transcript (no hard drop of the tail after 8 lines); topic from content, not the first line.

## [0.1.7] - 2026-12-05

### Fixed

- Ingest TCP: peer disconnect on Ctrl+C / bridge stop (`ConnectionResetError` / `BrokenPipeError` / `ConnectionAbortedError`, WinError 10054) is treated as normal shutdown (debug log only, no console traceback).

## [0.1.6] - 2026-12-05

### Fixed

- Whisper weights: download via `huggingface_hub.snapshot_download` into flat `models/faster-whisper/<name>/` (no Windows HF symlink cache); integrity check (`model.bin`, `config.json`, `tokenizer.json`, `vocabulary.*`) with auto re-download after interrupted/partial fetch.
- Accept `HF_API_KEY` as alias for `HF_TOKEN` from `.env`.

## [0.1.5] - 2026-12-05

### Fixed

- Windows `cmd.exe` cp1252: `--fetch-models` / `live` no longer crash on Unicode messages (`≈`, `—`, `…`); launcher sets `PYTHONUTF8=1`.

## [0.1.4] - 2026-12-05

### Fixed

- Portable zip now installs `jazz-scribe[asr-whisper]` into embeddable Python (faster-whisper + deps) so `live --asr faster_whisper` works without manual pip.
- `self-check` reports `asr-whisper faster_whisper=…` and **fails** on portable layouts missing it; CI/release verify `import faster_whisper` via extracted zip + cmd.exe exit code.
- `live` / `--fetch-models` fail-fast (or auto-pip on portable) with a one-line Windows install hint; Whisper load prints HuggingFace download progress path under `models/faster-whisper`.

## [0.1.3] - 2026-12-05

### Added

- `jazz-scribe.cmd live` — одна команда для живой записи: читает `.env`, поднимает ingest + SaluteJazz bridge, Ctrl+C → `protocol.md`; лог bridge в `logs/`.
- Packaging builds `bridge/browser/join_host.bundle.js` before pruning devDependencies.

### Changed

- User guide: точные команды live из portable zip (вместо «см. runbook»).

## [0.1.2] - 2026-12-05

### Fixed

- `jazz-scribe.cmd`: strip trailing `\` from `JAZZ_SCRIBE_HOME` so quoted `--app-home` is not corrupted on Windows (`--self-check` / `--fetch-models`).
- CI/release portable verify: invoke launcher via `cmd /c` so a failed self-check fails the job.

## [0.1.1] - 2026-12-05

### Changed

- ASR profiles: `balanced` / `quality` → faster-whisper **`large-v3-turbo` int8**; `fast` остаётся на **`small`** (низкая RAM / запас по N speakers).
- Turbo short-chunk anti-hallucination: stricter VAD/`min_chunk_s`/`no_speech`/`compression` thresholds, repetition post-filter, expanded blocklist.
- ~5 GB RAM warning + auto-fallback to `medium`/`small` (free-RAM probe) or explicit `--asr-low-memory` / `--asr-model`.
- `packaging/models.manifest.json` v2: disk/RAM estimates for profiles; `--fetch-models` prints size hints (slim portable zip still excludes weights).
- Docs: ADR-0002, `docs/research/asr-cpu.md`, user-guide, README, ASR/portable runbooks updated for turbo primary + v0.1.1.

### Fixed

- Short turbo segments less likely to emit subtitle-like or repetitive junk after post-filter.

## [0.1.0] - 2026-12-05

### Added

- **M5 harden:** meeting retention `meetings list|purge`, bridge TCP reconnect with backoff + `bridge_reconnected`, load simulator `load-sim` with RTF proxy, ASR lag → `asr_profile_changed`, release workflow on `v*` tags, live-join verification runbook for #4 ([`docs/runbook/live-join-verification.md`](docs/runbook/live-join-verification.md)).
- **M0 foundation:** repository scaffold — `.gitignore`, MIT license, issue/PR templates, Windows CI smoke pipeline, `CONTRIBUTING.md`, docs tree (architecture C4 stubs, ADR index + template, runbook/config/privacy/testing, Markdown backlog), minimal `jazz-scribe` Python package and smoke test, `.env.example`.
- **M1 research (proposed ADRs):** SaluteJazz Web SDK join (`0001`), CPU ASR (`0002`), LLM provider layer (`0003`), portable Windows packaging (`0004`), Python+JS bridge (`0005`) + research notes under `docs/research/`.
- Secret helper `jazz_scribe.secrets` for `JAZZ_SDK_KEY` / `JAZZ_SDK_KEY_FILE` (no value logging).
- **M2 skeleton:** IPC framing v1, meeting store, roster with rejoin, fixed-window segmenter, mock ASR, room simulator, incremental `transcript.jsonl`/`transcript.md`, CLI `simulate`/`replay`, `docs/architecture/ipc.md`.
- **M3 protocol LLM:** `LLMProvider` factory (`none` / local `openai_compatible` / `gigachat` with `allow_cloud`), extractive fallback, hierarchical chunk→merge, Russian prompts, `protocol.json` + `protocol.md`, CLI `protocol` / `simulate --protocol`.
- **ASR + bridge:** engine factory (gigaam/faster_whisper/mock/auto), energy/Silero VAD, TCP ingest server, Node SaluteJazz bridge (`bridge/`) with mock + SDK session scaffold.
- **M4 portable Windows:** `jazz-scribe.cmd` / optional `.ps1`, `--self-check`, `--fetch-models` + `packaging/models.manifest.json`, ASR profile specs + lag downgrade helper, `scripts/package-windows.ps1`, CI `package-windows` artifact `jazz-scribe-*-win-x64.zip`, runbook [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md).
- LLM protocol quality hardening for #23: stricter schema validation, `open_questions` object normalization, `meta.elapsed_ms` timing, and new golden/live protocol tests.
- Local LLM runbook (`docs/runbook/llm-local.md`) and verification report on real + synthetic RU transcripts (`docs/verification/llm-protocol-report-2026-12-05.md`).
- RU ASR CPU benchmark report for profile tuning: faster-whisper `small`/`medium`/`large-v3-turbo` + portable GigaAM (`onnx-asr`) with WER/RTF/RSS output in `docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md`.
- Synthetic RU benchmark script `scripts/benchmark_ru_asr.py` (no secrets, no model weights in git).
- Live SaluteJazz SDK join via Playwright + browser bundle; invite `?psw=` codec; `JAZZ_ROOM_URL` parsing; roster sync; PCM stats; live verification report for #4.
- Bridge launch helper + synthetic MediaStream PCM smoke tests.
- Live retest evidence `live-pcm-fix-1` for #16/#17 (two speakers, non-zero maxRms, separate tracks).

### Changed

- Version **0.1.0** — portable packaging + harden/retention/load-sim documented for release zip `jazz-scribe-0.1.0-win-x64.zip`.
- ADR-0003: **accepted** — local LLM default; cloud optional via `allow_cloud`; M3 implementation.
- ADR-0004, ADR-0005: **accepted** (portable Python/Node/Chromium in user profile OK).
- Tracker: GitHub Issues + `docs/backlog.md` only (no GitHub Projects / custom Labels).
- Privacy retention section: concrete CLI for purge/list.
- Russian LLM prompts updated for stronger anti-hallucination guidance and clearer chunk/merge constraints.
- Local model default updated to compact CPU profile (`qwen2.5:1.5b-instruct-q4_K_M`) for OpenAI-compatible providers.
- Whisper decode options: RU initial prompt + glossary, beam by profile, `no_speech_threshold`, `compression_ratio_threshold`, and output anti-hallucination post-filter.
- Portable faster-whisper download root under `JAZZ_SCRIBE_HOME` / user profile; `asr_chunk` latency/RTF/CPU events.
- Local scribe marked `bot: true` / `scribeLocal: true` in bridge events; SDK `sdkBot` documented as always null (#18).
- Release/version alignment for `v0.1.0`: docs, packaging text, README and smoke assertions now point to `0.1.0`.
- CI/release packaging now re-opens the produced zip and runs `jazz-scribe.cmd --self-check` from the extracted portable layout.

### Fixed

- Hardened local meeting artifacts with owner-only permissions on POSIX (`0700` for meeting dirs, `0600` for files) on write paths and self-check bootstrap.
- Live bridge no longer passes room passwords through `page.evaluate` args; browser join config now separates public values from secrets.
- Headless PCM silence: ignore Playwright `--mute-audio` so remote WebRTC tracks produce non-zero RMS (#16).
- Bridge Chromium PCM smoke skips when browsers are not installed (keeps CI `npm ci` without Playwright browsers from hanging).
- faster-whisper transcribe uses float32 PCM (avoids PyAV `metadata_errors` break on newer `av`).

### Docs

- README rewritten in Russian for the user release scenario.
- Added `docs/runbook/user-guide-ru.md` with Windows 10/11 no-admin setup, ASR profiles, LLM options, storage, ethics, and release limitations.

### Security

- Secrets patterns ignored by default (`*.env`, `secrets/`, model weights, meeting outputs, `jazz_sdk_key*`).
- SaluteJazz Studio key via **`JAZZ_SDK_KEY`** (or gitignored external file); never commit; rotate on leak (runbook).
