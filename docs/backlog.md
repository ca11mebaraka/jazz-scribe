# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
> Сверка с трекером: **2026-12-11** (задача #34 / issue [#58](https://github.com/ca11mebaraka/jazz-scribe/issues/58)). Источник статусов — живой GitHub, не память агента.

## Board

### Closed (GitHub `state=closed`)
| ID | Notes |
|----|-------|
| M0–M5 / #4 / #10 / #11 / #14 / #16–#18 / #22 / #23 / #27 | Исторические epic/ship (см. merged PR #5–#28 и др.); детальная археология не перепроверялась в #58 |
| [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42) [#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43) [#115](https://github.com/ca11mebaraka/jazz-scribe/issues/115) [#116](https://github.com/ca11mebaraka/jazz-scribe/issues/116) | Мусорные/probe-issues — **closed** |
| [#44](https://github.com/ca11mebaraka/jazz-scribe/issues/44)–[#51](https://github.com/ca11mebaraka/jazz-scribe/issues/51) | Windows field/portable DONE-волна — **closed** (заголовки `[DONE]` … → v0.1.2–v0.1.8) |
| [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) | run_meta latency + peak/tree RSS — **closed**; merged [#213](https://github.com/ca11mebaraka/jazz-scribe/pull/213) |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local bot / isLocal mapping — **closed**; merged [#214](https://github.com/ca11mebaraka/jazz-scribe/pull/214) |
| [#71](https://github.com/ca11mebaraka/jazz-scribe/issues/71) | Epic самотест — **closed** |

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
