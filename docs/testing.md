# Testing strategy

Цель: надёжный пайплайн на Windows CPU без живой встречи в каждом PR/push, плюс live/selftest и nightly evals.

Каталог ручных и автоматических кейсов к живым конференциям: [`test-cases-use-cases-ru.md`](test-cases-use-cases-ru.md).

## Layers

| Layer | What | When |
|-------|------|------|
| Unit | Сегментация, writers, ASR/VAD/polish, LLM, Jev client mocks, … | Каждый push/PR на `main` |
| Coverage floors | Global `fail_under=70`; critical cli/asr/protocol/postprocess/config ≥85% (`scripts/check-critical-coverage.py`) | Test job (py3.11 + 3.12) |
| Clean install | `scripts/verify_clean_install.py` (CI light; full pytest локально / `JAZZ_CLEAN_INSTALL_PYTEST=1`) | Test job (3.12) |
| Mutation (local) | `scripts/run-mutmut-core.sh` — polish / factory / asr config / dotenv | Manual / night QA |
| PowerShell | Pester `tests/powershell` via `scripts/run-powershell-tests.ps1` | CI job `powershell-tests` (ubuntu + pwsh) |
| README quickstart | `scripts/verify_readme_quickstart.py` (snippets in CI; full empty-venv locally) | Test job + local |
| Flake hunt | `scripts/run-flake-hunt.sh` — randomly + xdist across seeds | Manual / night QA |
| E2E / perf / privacy | mock pipeline e2e, help/import budgets, scrub_secrets, offline socket ban | Unit CI |
| Fixtures | PCM/события/эталонные транскрипты без ПДн | ASR/NLP regressions |
| Room simulator | Synthetic roster + PCM → pipeline | Integration CI |
| Windows CI | `windows-latest`: ruff, pytest, package zip + self-check | CI workflow |
| Offline selftest | `selftest --mode offline` (часто `--perfect-hyp`) | CI |
| Eval loop smoke | `evals loop --smoke` | CI |
| Eval loop nightly | Offline ≤ target_tier + `--analyze`; optional `--jev` (best-effort) | `evals-nightly.yml` |
| Jev acceptance (release) | `evals loop --jev --no-update-state`; fail без ключа | `jev-acceptance.yml` на релизном PR / `v*` |
| SOVA (secondary) | `fetch-corpus sova` + offline; `continue-on-error` | Nightly best-effort ([ADR-0009](adr/0009-sova-secondary-gate.md)) |
| Eval hillclimb | `evals hillclimb` — один рычаг | Manual / local |
| Live selftest | `selftest --mode live` dual-join | `selftest-live.yml` / manual; skip без `JAZZ_SDK_KEY` |
| Live room acceptance | Реальная комната SaluteJazz | Manual; verified 2026-12-04+ |

## Current state (v0.1.21)

- Unit + bridge tests + load-sim + retention.
- Package + Release на тегах `v*` (= HEAD `main`).
- Live SaluteJazz join + PCM + Whisper/GigaAM ASR; headless PCM silence исправлен (#20).
- Chat/control IPC v1.1; selftest dual-join; polish; SOVA tier 5; Jev opt-in.

## Fixtures guidelines

- Только синтетика или добровольные образцы без ПДн.
- Не коммитить длинные сырые записи встреч.
- Selftest: `smoke_ru` (T0 golden), `meeting_ru` (T1 golden), `hard_terms_ru` (T2), `fast_speech_ru` (T3), `multi_speaker_ru` / `noise_ru` / `interruptions_ru` / `three_speakers_ru` / `five_speakers_ru` (T4), `sova_rudevices` (T5, audio вне git).
- Stress без SaluteJazz: `stress-sim`, `load-sim --async-asr --measure-ram`, `long-meeting-sim` (ускоренные 2–3 ч + GigaAM >25 с stitch + VmRSS plateau / `--resume`), `contention-sim` (4 трека + `--cpu-contention-threads` / `--mixed-language`), `resilience-load` (30+ speakers / churn / silence / noise / flap), **`chaos-soak --seed N --hours H`** (seeded failure injection + invariants; mock only; см. [`docs/runbook/chaos-soak-ru.md`](runbook/chaos-soak-ru.md)). Nightly: seeds `1,8,21` `--ci-short` в `evals-nightly.yml`.
- Bridge Node: `npm test` / `npm run lint` / `npm run test:coverage` (c8 floors); mock races + bad IPC + process guards.
- Wave5 resilience: `tests/test_wave5_resilience.py` (watchdogs, deferred ASR, word attribution, mock cycle).
- Wave6: `tests/test_wave6_resilience.py` (150 м long-sim gates, deferred stitch, glossary/participants, SOVA baseline ceiling); live selftest asserts 5 utt + engine/model/version.
- Wave7: `tests/test_wave7_resilience.py` (48→16 resample + WER/loss curve, secret scrub/artifact scan, concurrent isolation/pool, record-only + wav SIGKILL recover); bridge `pcm_math` resample + process_guards scrub.
- Wave8: `tests/test_wave8_sample_rate.py` (boundary 8/16/24/44.1/48 кГц + stereo→mono, live warn, live≤offline WER, deferred 48 кГц→16 кГц); bridge ipc/pcm_math rate tags.
- Wave9: `tests/test_wave9_overload.py` (auto-defer under slow ASR, 4 concurrent async ASR + protocol + recording, resilience-load→deferred→protocol).
- Wave10: `tests/test_preflight_wave10.py` (WAV hours estimate, mock preflight JSON, RTF warn, TLS DNS fail, live warnings-only, CLI help).
- `--self-check`: кириллица/пробелы, cp1252, Chromium/AV, права записи / не Program Files.
- Дизайн: [`design/selftest-ru.md`](design/selftest-ru.md), [`design/autonomous-eval-loop-ru.md`](design/autonomous-eval-loop-ru.md).

## Live acceptance checklist

Операционный runbook: [`runbook/live-join-verification.md`](runbook/live-join-verification.md).

1. Бот виден под disclosure-именем. **(pass)**
2. Два+ участника → раздельные реплики в `transcript.*`. **(pass после PCM fix #20; live ASR reports)**
3. Join/leave в `events.jsonl`. **(pass)**
4. После окончания — `protocol.md` / `provider=none`. **(pass)**
5. Без admin; секреты только env/Secrets. **(pass)**

## Quality bars

- ASR: WER на RU golden + SOVA secondary; RTF с запасом при N говорящих.
- Protocol: структура MeetingProtocol; Jev additive на synthetic.
- Reliability: crash не теряет уже сброшенный транскрипт.
