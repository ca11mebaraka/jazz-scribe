# Testing strategy

Цель: надёжный пайплайн на Windows CPU без живой встречи в каждом PR, плюс отдельный приёмочный контур на тестовой комнате.

## Layers

| Layer | What | When |
|-------|------|------|
| Unit | Сегментация, writers, config parsing, LLM prompt assembly, pure functions | Every PR (M2+) |
| Fixtures | Записанные PCM/события/эталонные транскрипты **без** конфиденциальных данных | ASR/NLP regressions |
| Room simulator | Имитатор моста: synthetic roster + PCM → pipeline без SaluteJazz | Integration CI |
| Windows CI | `windows-latest`: lint, tests, **package-windows** zip + `--self-check` | Every PR |
| Offline selftest | Корпус + WER/CER scorer (`jazz-scribe selftest --mode offline`) | Every PR |
| Eval loop smoke | `jazz-scribe evals loop --smoke` (T0 golden, history/report) | Every PR |
| Eval loop nightly | Offline corpora ≤ `evals/state.json` target_tier + `--analyze` (promote/rollback) | Schedule / `workflow_dispatch` (`.github/workflows/evals-nightly.yml`) |
| Eval hillclimb | `jazz-scribe evals hillclimb` — один рычаг, offline noisy hyps, черновик PR | Manual / local; не в PR smoke |
| Live selftest | Dual-join path C + RMS/latency gates (`selftest --mode live`) | `workflow_dispatch` / manual; needs `JAZZ_SDK_KEY`; skip if absent |
| Live room acceptance | Реальная тестовая комната SaluteJazz | Manual / scheduled; **pending** dedicated test room |

## Current state (M5 / 1.0)

- Unit: transport, roster/store, crash-flush, ASR/VAD, LLM, self-check, model fetch, profiles, **retention/purge**, **load-sim**, **profile downgrade events**.
- Room simulator + **load-sim** (`speakers`/`rounds`, `rtf_proxy` in `run_meta.json`).
- Bridge: TCP reconnect backoff tests (`bridge/test/reconnect.test.mjs`).
- Package + **Release** workflow on `v*` tags → `jazz-scribe-<ver>-win-x64.zip`.
- Live SaluteJazz — join verified 2026-12-04 (#4 report); headless PCM silence follow-up.

## Fixtures guidelines

- Только синтетика или добровольно записанные образцы без ПДн.
- Не коммитить длинные сырые записи встреч; держать короткие клипы в `tests/fixtures/` при необходимости.
- Эталоны для WER и качества протокола версионируются рядом с метриками.
- Selftest корпусы (RU): `tests/fixtures/selftest/` и packaged `src/jazz_scribe/selftest/fixtures/` — `smoke_ru` (T0, golden), `meeting_ru` (T1, golden), `hard_terms_ru` (T2), `fast_speech_ru` (T3), `multi_speaker_ru` (T4). Метаданные: `tier`, `tags`, `max_wer`/`max_cer`, `golden`. Пороги tier: `config/evals.toml`. WAV 16 kHz mono в `audio/<corpus_id>/` (все T0–T4 упакованы; ~4 MiB). Генерация/перегенерация: `python -m jazz_scribe.selftest.tts_cli --corpus hard_terms_ru --provider espeak-ng` (локальный TTS; cloud выключен по умолчанию). Дизайн: [`selftest-ru.md`](design/selftest-ru.md), eval loop: [`autonomous-eval-loop-ru.md`](design/autonomous-eval-loop-ru.md), baseline: [`verification/evals-baseline-0.1.17-ru.md`](verification/evals-baseline-0.1.17-ru.md).

## Room simulator

Совместим с IPC v1 (`docs/architecture/ipc.md`): synthetic roster + PCM → pipeline без Web SDK.

## Live acceptance

Операционный runbook: [`docs/runbook/live-join-verification.md`](runbook/live-join-verification.md).  
Отчёт 2026-12-04: [`docs/verification/live-join-report-2026-12-04.md`](verification/live-join-report-2026-12-04.md).

Чек-лист:

1. Бот виден в комнате под disclosure-именем. **(pass)**
2. Два+ участника → раздельные реплики в `transcript.*`. **(blocked: headless PCM `maxRms=0`)**
3. Join/leave отражены в `events.jsonl`. **(pass for join / roster sync)**
4. После окончания — `protocol.md` (или корректный режим `llm=none`). **(pass, empty transcript)**
5. Повторный запуск не требует админ-прав; секреты только из env/Secrets. **(pass)**

## Quality bars (targets, refined in M1 spikes)

- ASR: WER на русском тестовом наборе; RTF с запасом при N одновременных говорящих.
- Protocol: структурированные поля (решения, owners, due) на эталонных транскриптах.
- Reliability: падение процесса не теряет уже сброшенный на диск транскрипт.
