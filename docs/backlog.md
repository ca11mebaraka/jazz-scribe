# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
> Сверка с трекером: **2026-12-11** (задача #34 / issue [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58)). Источник статусов — живой GitHub, не память агента.

## Board

### Closed (GitHub `state=closed`)
| ID | Notes |
|----|-------|
<<<<<<< HEAD
| M0–M5 / #4 / #10 / #11 / #14 / #16–#18 / #22 / #23 / #27 | Исторические epic/ship (см. merged PR #5–#28 и др.); детальная археология не перепроверялась в #58 |
| [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42) [#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43) [#115](https://github.com/ca11mebaraka/jazz-scribe/issues/115) [#116](https://github.com/ca11mebaraka/jazz-scribe/issues/116) | Мусорные/probe-issues — **closed** |
| [#44](https://github.com/ca11mebaraka/jazz-scribe/issues/44)–[#51](https://github.com/ca11mebaraka/jazz-scribe/issues/51) | Windows field/portable DONE-волна — **closed** (заголовки `[DONE]` … → v0.1.2–v0.1.8) |
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | run_meta latency + peak/tree RSS — **closed**; merged [#213](https://github.com/ca11mebaraka/jazz-scribe/pull/213) |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local bot / isLocal mapping — **closed**; merged [#214](https://github.com/ca11mebaraka/jazz-scribe/pull/214) |
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) | Epic самотест — **closed** |
=======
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
| [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) | Epic M1 research — **closed** (аудит 2026-12-11 / `main`@`9a60687` / v0.1.33): A1–A6 выполнены; итог [`research/m1-epic-closeout-2026-12-11-ru.md`](research/m1-epic-closeout-2026-12-11-ru.md); stale «live pending» снят в [`salutejazz-connection.md`](research/salutejazz-connection.md) |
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
>>>>>>> 2607e96 (docs(m1): closeout Epic #3 — live verified research + short audit summary)

### Open — в работе / в PR
| ID | GitHub | PR (факт) | Notes |
|----|--------|-----------|-------|
| [#53](https://github.com/ca11mebaraka/jazz-scribe/issues/53) | **open** | [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) open (`feat(llm): portable Ollama…`) | Частично в PR; issue не закрыт |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | **open** | [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) open (harness); draft-design [#216](https://github.com/ca11mebaraka/jazz-scribe/pull/216) | Related к замерам ASR latency |
| [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) | **open** | [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) open (AudioWorklet); draft-design [#219](https://github.com/ca11mebaraka/jazz-scribe/pull/219) | Замена ScriptProcessor |
| [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58) | **open** | этот sync-PR | Закрыть при merge (`Closes #58`) |

### Open — без активного merge-ready PR (на момент сверки)
| ID | GitHub | Notes |
|----|--------|-------|
| [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) | **open** | Epic M1 research — issue всё ещё open (исторически ADR/research уже в репо; **не** помечать closed без закрытия в GitHub) |
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | **open** | Bug ASR lag RTF / fast≠small / Anton track — **issue open**; утверждения «fixed в v0.1.9» из старого backlog **сняты** до закрытия issue или явной ссылки на merged PR |
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | **open** | Epic чат+команды — issue open (подзадачи могли быть closed раньше; полный аудит #62–#68 в #58 **не** перепроверялся → см. «не проверено») |
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | **open** | Eval loop dashboard — issue open |
| [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) | **open** | JEV в тестировании — issue open |

### Параллельные open PR (не #44–#56)
| PR | Notes |
|----|-------|
| [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) | macOS MVP packaging / paths — **open** |
| [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) | draft «НЕ МЕРЖИТЬ» `macos/mvp-combined` |
| [#218](https://github.com/ca11mebaraka/jazz-scribe/pull/218) | omm-пилот — **closed без merge** (`merged=false`) |

### Вне issues / UX (не статус GitHub Issues)
| Тема | Notes |
|------|-------|
| Jargon packs по умолчанию | Пока opt-in (`--asr-glossary-file` / manifest); product default — только после апрува |
| Torch / torchaudio bump | Кандидат в отдельной ветке; **не merge без решения заказчика** |
| Authenticode / code signing | Release даёт SHA256SUMS, не `signtool` |
| LLM ≥3B hybrid | Кандидат на улучшение protocol quality |
| Long-form ASR gap | pause-snap promoted; gap полностью не закрыт |

### Tracker process
См. [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
Правило закрытия: issue закрывает исполнитель **сразу при merge PR** со ссылкой на PR; `[DONE]` в заголовке запрещён; probe-issues только по поручению владельца.

## Не проверено в сверке #58
- Полный аудит всех исторических closed-epic (#2/#4/#6/… и подзадач #61/#71): не перечитывались все comments/linked PRs.
- Фактическое «выполнено ли» содержимое open-issues #3/#59/#61/#108/#114 в коде/релизах — только факт `state=open` на GitHub.
- Полевые цифры ASR latency на reference Windows laptop (#55) и live AudioWorklet на реальной конференции (#56).

## Customer blockers (кратко)
| Item | Status (док, не issue-state) |
|------|------------------------------|
| Test room / `JAZZ_SDK_KEY` | Через secrets / session env only |
| SDK text chat | Product path через chatPlugin (см. design chat) |
| Jev / TypeSafe | `TYPESAFE_API_KEY`; gate/workflow — см. design/runbook Jev |
