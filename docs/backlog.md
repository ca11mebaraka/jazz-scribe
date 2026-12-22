# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
> Сверка с трекером: **2026-12-22** (Europe/Moscow; `main` @ `8b39005` после релиза v0.1.38; live GitHub). Источник статусов — живой GitHub, не память агента.

## Board

### Closed (GitHub `state=closed`)
| ID | Notes |
|----|-------|
| M0–M5 / #4 / #10 / #11 / #14 / #16–#18 / #22 / #23 / #27 | Исторические epic/ship (см. merged PR #5–#28 и др.); детальная археология не перепроверялась в #58 |
| [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42) [#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43) [#115](https://github.com/ca11mebaraka/jazz-scribe/issues/115) [#116](https://github.com/ca11mebaraka/jazz-scribe/issues/116) | Мусорные/probe-issues — **closed** |
| [#44](https://github.com/ca11mebaraka/jazz-scribe/issues/44)–[#51](https://github.com/ca11mebaraka/jazz-scribe/issues/51) | Windows field/portable DONE-волна — **closed** (заголовки `[DONE]` … → v0.1.2–v0.1.8) |
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | run_meta latency + peak/tree RSS — **closed**; merged [#213](https://github.com/ca11mebaraka/jazz-scribe/pull/213) |
| [#53](https://github.com/ca11mebaraka/jazz-scribe/issues/53) | Portable Ollama + GigaChat gateway — **closed**; merged [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local bot / isLocal mapping — **closed**; merged [#214](https://github.com/ca11mebaraka/jazz-scribe/pull/214) |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | ASR latency measure harness — **closed**; merged [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) (field numbers на ноутбуке владельца — вне issue-state) |
| [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) | AudioWorklet PCM capturer — **closed**; merged [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) |
| [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58) | Sync backlog board — **closed**; merged [#221](https://github.com/ca11mebaraka/jazz-scribe/pull/221) |
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | Epic чат+команды `/scribe` — **closed** (2026-12-13); дельта start/stop/note влита [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) |
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) | Epic самотест — **closed** |
| [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) | Epic M1 research — **closed** при merge #222: аудит `main`; итог [`research/m1-epic-closeout-2026-12-11-ru.md`](research/m1-epic-closeout-2026-12-11-ru.md) |
| [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) | Jev в тестировании — **closed** (2026-12-13); реализация `src/jazz_scribe/jev/`; релизный гейт обязателен с v0.1.34+ |
| [#239](https://github.com/ca11mebaraka/jazz-scribe/issues/239) | Portable runbook relative links — **closed**; gate `test_runbook_portable_links.py` |
| [#235](https://github.com/ca11mebaraka/jazz-scribe/issues/235) [#236](https://github.com/ca11mebaraka/jazz-scribe/issues/236) | Audit findings JS-LLM-0001 / JS-TEST-0002 — **closed** после Dot VERIFIED (2026-12-14) |
| [#262](https://github.com/ca11mebaraka/jazz-scribe/issues/262) | P1 reconnect join-до-left / кириллица↔латиница / scribeLocal — **closed**; merged [#263](https://github.com/ca11mebaraka/jazz-scribe/pull/263) |
| [#264](https://github.com/ca11mebaraka/jazz-scribe/issues/264) | P1 нечёткий фильтр кросс-спикерного эха — **closed**; merged [#265](https://github.com/ca11mebaraka/jazz-scribe/pull/265) |
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | ASR lag / GigaAM `set_profile` — **closed**; merged [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261) |

### Open — в работе / в PR
| ID | GitHub | PR (факт) | Notes |
|----|--------|-----------|-------|
| [#268](https://github.com/ca11mebaraka/jazz-scribe/issues/268) | **open** | draft [#269](https://github.com/ca11mebaraka/jazz-scribe/pull/269) | P1 полевой дефект; синтетика only; issue закрывает исполнитель при merge |
| [#251](https://github.com/ca11mebaraka/jazz-scribe/issues/251) | **open** | Stage 1: замеры [#253](https://github.com/ca11mebaraka/jazz-scribe/pull/253) + docs итоги [#252](https://github.com/ca11mebaraka/jazz-scribe/pull/252) | Linux spike **done** / гейт ΔWER **FAIL** (+6,945 / +2,414 п.п.); official INT8 **SKIPPED**; default v2; [`design/ASR_STAGE1_OUTCOMES_RU.md`](design/ASR_STAGE1_OUTCOMES_RU.md) |
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | **open** | dashboard MVP в main через [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224); follow-ups возможны | Не путать с закрытием эпика |
| [#227](https://github.com/ca11mebaraka/jazz-scribe/issues/227) | **open** | onboarding audit protocol | Refs [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226); **не** Closes #226 |
| [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) | **open** | — | Постоянный `[AUDIT]` журнал; не закрывать |

### Open — без активного merge-ready PR / в приёмке
| ID | GitHub | Notes |
|----|--------|-------|
| macOS MVP [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) | PR **open** / draft | Упаковка zip+shell / paths / combined — **не в main**; клиентская приёмка на M3 — в приёмке, не shipped |

### Параллельные open PR (не #44–#56)
| PR | Notes |
|----|-------|
| [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) | macOS MVP packaging / paths — **open** (не в main) |
| [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) | draft «НЕ МЕРЖИТЬ» `macos/mvp-combined` |

### Вне issues / UX (не статус GitHub Issues)
| Тема | Notes |
|------|-------|
| Jargon packs по умолчанию | Пока opt-in (`--asr-glossary-file` / manifest); product default — только после апрува |
| Torch / torchaudio bump | Кандидат в отдельной ветке; **не merge без решения заказчика** |
| ASR GigaAM v4 INT8 / Silero ONNX | Docs [#248](https://github.com/ca11mebaraka/jazz-scribe/pull/248); Stage 1 measurements [#253](https://github.com/ca11mebaraka/jazz-scribe/pull/253) + outcomes [#252](https://github.com/ca11mebaraka/jazz-scribe/pull/252); **гейт WER FAIL**; **product default v2** |
| Authenticode / code signing | Release даёт SHA256SUMS, не `signtool` |
| LLM ≥3B hybrid | Кандидат на улучшение protocol quality |
| Long-form ASR gap | pause-snap promoted; gap полностью не закрыт |

### Audit findings (независимый аудит Dot)
Протокол: [`AUDIT_PROTOCOL.md`](../AUDIT_PROTOCOL.md). Индекс: [`docs/audit/`](audit/).  
Постоянный журнал (не закрывать): [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226).  
| Finding | GitHub | Remediatия | Статус |
|---------|--------|------------|--------|
| [#235](https://github.com/ca11mebaraka/jazz-scribe/issues/235) JS-LLM-0001 | **closed** (2026-12-14) | fix [#245](https://github.com/ca11mebaraka/jazz-scribe/pull/245) | **VERIFIED / closed** владельцем после Dot; backlog sync |
| [#236](https://github.com/ca11mebaraka/jazz-scribe/issues/236) JS-TEST-0002 | **closed** (2026-12-14) | fix [#246](https://github.com/ca11mebaraka/jazz-scribe/pull/246) | **VERIFIED / closed** владельцем после Dot; backlog sync |

Новые findings: закрывает только Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`; remediation PR → `Refs`, не `Closes`.

### Tracker process
См. [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
Правило закрытия: implementation issue закрывает исполнитель **сразу при merge PR** со ссылкой на PR; `[DONE]` в заголовке запрещён; probe-issues только по поручению владельца.  
Audit findings — исключение (см. выше и протокол §7).

## Не проверено в сверке
- Полевые цифры ASR latency на reference Windows laptop (#55 harness в main; цифры владельца — отдельно) и live AudioWorklet на реальной конференции (#56 код в main).
- Живой ASR lag (#59): issue **closed**, GigaAM `set_profile` влит [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261). Опциональный field-smoke late-join на ноутбуке владельца в этой сверке не прогонялся.
- macOS zip на MacBook Air M3 (#208/#209/#211 не в main).
- Stage 1 (#251): Linux measurements in #253; docs outcomes in #252. Official INT8 / Win field / green ΔWER gate — **ещё нет** (SKIPPED / NOT RUN / FAIL).

## Customer blockers (кратко)
| Item | Status (док, не issue-state) |
|------|------------------------------|
| Test room / `JAZZ_SDK_KEY` | Через secrets / session env only |
| SDK text chat | Product path через chatPlugin; `/scribe` команды — в main (#61 closed) |
| Jev / TypeSafe | `TYPESAFE_API_KEY`; gate обязателен для релизов; #114 closed |
| Живой ASR Windows (#59) | Код на tip + GigaAM profile reload; field-smoke опционален |
