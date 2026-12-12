# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
> Сверка с трекером: **2026-12-12** (база #34/#58 + M1 closeout #3 / PR #222; live GitHub). Источник статусов — живой GitHub, не память агента.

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
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) | Epic самотест — **closed** |
| [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) | Epic M1 research — **closed** при merge этого PR (#222): аудит `main`@`c3e8e9c` / v0.1.33; A1–A6; итог [`research/m1-epic-closeout-2026-12-11-ru.md`](research/m1-epic-closeout-2026-12-11-ru.md); stale «live pending» снят в [`salutejazz-connection.md`](research/salutejazz-connection.md) |

### Open — в работе / в PR
| ID | GitHub | PR (факт) | Notes |
|----|--------|-----------|-------|
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | **open** | [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) open (eval dashboard) | MVP dashboard; не в main |
| [#227](https://github.com/ca11mebaraka/jazz-scribe/issues/227) | **open** | onboarding audit protocol (этот docs PR) | Refs [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226); **не** Closes #226 |
| [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) | **open** | — | Постоянный `[AUDIT]` журнал; не закрывать |

### Open — без активного merge-ready PR (на момент сверки)
| ID | GitHub | Notes |
|----|--------|-------|
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | **open** | Bug ASR lag RTF / fast≠small / Anton track — **issue open**; утверждения «fixed в v0.1.9» из старого backlog **сняты** до закрытия issue или явной ссылки на merged PR |
| [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) | **open** | Epic чат+команды — issue open; дельта `/scribe start|stop|note` влита [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) (Related, не Closes) |
| [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) | **open** | JEV в тестировании — issue open |

### Параллельные open PR (не #44–#56)
| PR | Notes |
|----|-------|
| [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) | macOS MVP packaging / paths — **open** (не в main) |
| [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) | draft «НЕ МЕРЖИТЬ» `macos/mvp-combined` |
| [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) | eval dashboard — **open** |
| [#218](https://github.com/ca11mebaraka/jazz-scribe/pull/218) | omm-пилот — **closed без merge** (`merged=false`) |

### Вне issues / UX (не статус GitHub Issues)
| Тема | Notes |
|------|-------|
| Jargon packs по умолчанию | Пока opt-in (`--asr-glossary-file` / manifest); product default — только после апрува |
| Torch / torchaudio bump | Кандидат в отдельной ветке; **не merge без решения заказчика** |
| Authenticode / code signing | Release даёт SHA256SUMS, не `signtool` |
| LLM ≥3B hybrid | Кандидат на улучшение protocol quality |
| Long-form ASR gap | pause-snap promoted; gap полностью не закрыт |

### Audit findings (независимый аудит Dot)
Протокол: [`AUDIT_PROTOCOL.md`](../AUDIT_PROTOCOL.md). Индекс: [`docs/audit/`](audit/).  
Постоянный журнал (не закрывать): [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226).  
Реестр findings: только реальные Issues от аудитора — **сейчас пусто** (фиктивные задачи не заводятся).  
Закрытие finding: только Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`; remediation PR → `Refs`, не `Closes`.

### Tracker process
См. [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
Правило закрытия: implementation issue закрывает исполнитель **сразу при merge PR** со ссылкой на PR; `[DONE]` в заголовке запрещён; probe-issues только по поручению владельца.  
Audit findings — исключение (см. выше и протокол §7).

## Не проверено в сверке
- Полный аудит всех исторических closed-epic (#2/#4/#6/… и подзадач #61/#71): не перечитывались все comments/linked PRs.
- Полевые цифры ASR latency на reference Windows laptop (#55 harness в main; цифры владельца — отдельно) и live AudioWorklet на реальной конференции (#56 код в main).
- macOS zip на MacBook Air M3 (#208/#209 не в main).

## Customer blockers (кратко)
| Item | Status (док, не issue-state) |
|------|------------------------------|
| Test room / `JAZZ_SDK_KEY` | Через secrets / session env only |
| SDK text chat | Product path через chatPlugin (см. design chat); `/scribe` команды — [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) |
| Jev / TypeSafe | `TYPESAFE_API_KEY`; gate/workflow — см. design/runbook Jev |
