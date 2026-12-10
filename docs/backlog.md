# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).

Эпики: #2 M0 ✓ · #3 M1 ✓ · #4 live join ✓ · #6 M2 ✓ · #8 M3 ✓ · #10 ASR+bridge ✓ · #11 M4 ✓ · #14 M5 ✓ · **#61 чат+команды** ✓ · **#71 самотест** ✓ · **#108 eval loop** ✓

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
| #18 SDK bot flag | Documented limitation (disclosure + local `bot: true`); SDK `sdkBot` null → follow-up [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) |
| #22 RU ASR quality | Merged #26 |
| #23 LLM protocol quality | Merged #25 |
| #27 turbo ASR profiles | Merged #28; tag v0.1.1 |
| [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) | Epic M1 research — ADR 0001–0005 + research + live room; **закрыть** (чеклист выполнен) |
| [#44](https://github.com/ca11mebaraka/jazz-scribe/issues/44) | Windows launcher trailing slash — #30 / **v0.1.2** |
| [#45](https://github.com/ca11mebaraka/jazz-scribe/issues/45) | Portable ASR zip deps — #34 / **v0.1.4** |
| [#46](https://github.com/ca11mebaraka/jazz-scribe/issues/46) | cp1252 fetch-models — #35 / **v0.1.5** |
| [#47](https://github.com/ca11mebaraka/jazz-scribe/issues/47) | Resilient Whisper download — #37 / **v0.1.6** |
| [#48](https://github.com/ca11mebaraka/jazz-scribe/issues/48) | Quiet Ctrl+C ingest — #38 / **v0.1.7** |
| [#49](https://github.com/ca11mebaraka/jazz-scribe/issues/49) | Hallucination filters — #39 / **v0.1.8** |
| [#50](https://github.com/ca11mebaraka/jazz-scribe/issues/50) | Session folders + extractive — #40 / **v0.1.8** |
| [#51](https://github.com/ca11mebaraka/jazz-scribe/issues/51) | Field test Windows v0.1.7 — findings → #39/#40 / **v0.1.8** |
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | ASR lag RTF~4.8 / fast≠small / Anton track — fixed **v0.1.9** (#60) |
| [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58) | Sync backlog #44–#56 — superseded; этот sync 2026-12-05 |
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | Epic чат+команды — #62–#68 закрыты; релиз **v0.1.10** / ACL **v0.1.11** |
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) | Epic самотест — #72–#81 закрыты; релиз **v0.1.10**+ |
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | Eval loop A–E + history/state; релиз **v0.1.17**–**v0.1.19**; nightly `evals-nightly.yml` |
| [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) | Jev design + решения заказчика + wave 1 protocol judge (`evals loop --jev`); в **v0.1.17** |
| Housekeeping probes | [#1](https://github.com/ca11mebaraka/jazz-scribe/issues/1) `test-permissions`; [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42)/[#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43) perm-check; [#115](https://github.com/ca11mebaraka/jazz-scribe/issues/115)/[#116](https://github.com/ca11mebaraka/jazz-scribe/issues/116) accidental probes — **владельцу закрыть** |
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | run_meta latency + peak RAM | **Done wave 11:** `peak_rss_mb` / `p50_latency_ms` / `max_latency_ms` в live `run_meta` + per-chunk `latency_ms` в events; тесты + user-guide. Закрыть issue вручную (агент 403 на PATCH). |

### Ready (актуальный backlog)
| ID | Task | Notes |
|----|------|-------|
| [#53](https://github.com/ca11mebaraka/jazz-scribe/issues/53) | Windows LLM: portable Ollama + GigaChat | Ollama no-admin задокументирован и smoke (`docs/verification/llm-protocol-report-2026-12-05.md`, `docs/runbook/llm-local.md`). **GigaChat на Windows live/portable — не верифицирован** (код+моки есть). |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local participant bot flag still null | Limitation SDK; disclosure + local `bot: true`. Ждём флаг вендора. |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | Real ASR latency measurements on Windows | **Partial (wave 11):** процедура [`docs/verification/windows-asr-latency-procedure-ru.md`](verification/windows-asr-latency-procedure-ru.md). **Цифры fast/balanced на reference Windows laptop — ещё нет** (нужен полевой прогон). |
| [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) | Replace ScriptProcessor with AudioWorklet | `join_host.mjs` всё ещё `createScriptProcessor`. Крупное / SDK-зависимое — не трогать без решения заказчика. |

### Backlog (вне issues / UX)
| ID | Task |
|----|------|
| — | **`JAZZ_ASR_UNLOAD_IDLE_S` (unload idle ASR)** — убрано из PR #213: `try_unload` обнулял `_model`/`_whisper` без lazy reload → ASR ломался после паузы. Нужны `unload()` + `ensure_loaded()` на GigaAM/Whisper + тест unload→следующий `transcribe`. Design Q5: [`rss-profile-windows-task29-ru.md`](design/rss-profile-windows-task29-ru.md). |
| — | **Jargon packs по умолчанию?** Gate ночи: ASR-like term-acc **+91 п.п.** vs default, SOVA WER flat ([`glossary-asr-terms-2026-12-06`](verification/glossary-asr-terms-2026-12-06/README.md)). **Решение пока: packs остаются opt-in** (`--asr-glossary-file` / `config/glossaries/manifest.toml`); product default не расширяем до явного апрува + реальных IT WAV. FP/ROC: [`jargon-sets-ru.md`](design/jargon-sets-ru.md). |
| — | **Torch / torchaudio bump → 2.13.0 + torchaudio 2.11.0 (CPU)** — кандидат готов в ветке [`cursor/torch-bump-2.13-ca2f`](https://github.com/ca11mebaraka/jazz-scribe/tree/cursor/torch-bump-2.13-ca2f); **не merge без решения заказчика**. pip-audit clean; SOVA WER 0.05295 vs pin 0.052; RTF 0.0728; zip ожидаемо −~80 МиБ. Нужен GigaAM **git 1.0.0** (PyPI 0.1.0 caps torch≤2.5.1) + Windows Release dry-run. Отчёт: [`qa-torch-bump-2026-12-06-ru.md`](verification/qa-torch-bump-2026-12-06-ru.md). Аудит: [`qa-deps-audit-2026-12-06-ru.md`](verification/qa-deps-audit-2026-12-06-ru.md). |
| — | **Authenticode / code signing** — Release даёт SHA256SUMS, **не** `signtool`. Нужен сертификат заказчика + шаг в `release.yml` / runbook. См. [`qa-release-workflow-static-2026-12-06-ru.md`](verification/qa-release-workflow-static-2026-12-06-ru.md). Electron UX — рядом, тоже needs cert. |
| — | **LLM ≥3B для протокола (hybrid)** — Round 9: Qwen2.5-1.5B ≈ rules на decisions; честный hybrid win на probe ждёт **3B+** (Ollama/llama.cpp). ADR 0012 / [`llm-local.md`](runbook/llm-local.md) §7–8. |
| — | **Long-form ASR gap (остаток ~+2.3 п.п.)** — pause-snap ±1 s + 0.5 s overlap **promoted** ([ADR-0015](adr/0015-gigaam-pause-snap-longform.md), [`pause-snap`](verification/sova-asr-hillclimb-2026-12-05/pause-snap/README.md)): @~20 min WER 0.107→0.096, gap 3.48→2.32 pp; sealed 0.034. Полностью не закрыт — след.: customer long WAV / alignment. |
| — | **QA core/CLI (ночь 2026-12-06):** раунды 2–10 — coverage/mutmut/matrix; evals/Pester/CLI UX; flake hunt; e2e/perf/privacy; Windows/durability/fuzz/compat; doctor/completion; newbie docs; mypy/complexity/settings/logging; **регрессия vs v0.1.21**; финальный candidate gate + morning checklist — **закрыто**. Доп.: апгрейд 0.1.19/0.1.21 + unicode CLI e2e + негативы RU — [`qa-upgrade-paths-negatives-2026-12-06-ru.md`](verification/qa-upgrade-paths-negatives-2026-12-06-ru.md); docs drift ↔ argparse + architecture sync + coverage gaps — [`qa-docs-drift-coverage-2026-12-06-ru.md`](verification/qa-docs-drift-coverage-2026-12-06-ru.md); Hypothesis fuzz/properties (settings/glossary/events/protocol/paths) — [`qa-hypothesis-fuzz-2026-12-06-ru.md`](verification/qa-hypothesis-fuzz-2026-12-06-ru.md). Отчёты: [`qa-night-core-cli-2026-12-06-ru.md`](verification/qa-night-core-cli-2026-12-06-ru.md), [`qa-regression-vs-0.1.21-2026-12-06-ru.md`](verification/qa-regression-vs-0.1.21-2026-12-06-ru.md). Утро: [`docs/morning-checklist-ru.md`](morning-checklist-ru.md). Метрики SOVA/hillclimb не тюнили. |

### Tracker process
См. [`docs/tracker-process-ru.md`](tracker-process-ru.md).

**Права агента (проверено 2026-12-05, `cursor[bot]`):**
- Create issue: OK (`issues=write` на POST)
- Comment / PATCH close: **403** `Resource not accessible by integration` (`X-Accepted-Github-Permissions: issues=write`)
- Create PR: **403** (`pull_requests=write`)
- Contents push to `main`: OK

Владелец: выдать GitHub App **Issues: Read and write** так, чтобы работали update+comments (и желательно **Pull requests: write**), либо закрывать `[DONE]` вручную по списку в отчёте уборки.

## Customer blockers
| Item | Status |
|------|--------|
| Test room + password | Provided for live check (session env / Secrets only) |
| `JAZZ_SDK_KEY` | Present on agent VM (length-only in logs) |
| Headless non-silent PCM | Fixed (#20) |
| Real ASR live transcript | Done (#21) |
| Release tags through `v0.1.21` | On `main` (CI green); portable zip via release workflow |
| SDK text chat API | **Go** — `chatPlugin` (#62); product path #63–#67 shipped |
| Selftest room | SDK `createRoom` (#71/#72) |
| Selftest audio publish | **Go** — MediaStreamDestination → `setUserAudioInput` (#72) |
| Jev / TypeSafe | Решения зафиксированы; секрет `TYPESAFE_API_KEY`; wave 1 shipped |
