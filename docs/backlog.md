# Backlog board (Markdown)

> Issues + этот файл. Без Projects/Labels.  
> Процесс: [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
> Сверка с трекером: **2026-12-14** (Europe/Moscow; `main` @ `e0fdb8d` / v0.1.36; live GitHub). Источник статусов — живой GitHub, не память агента.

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

### Open — в работе / в PR
| ID | GitHub | PR (факт) | Notes |
|----|--------|-----------|-------|
| [#250](https://github.com/ca11mebaraka/jazz-scribe/issues/250) | **open** | rebase [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) / [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209); refresh `macos/mvp-combined` | Живая приёмка M3; draft [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) **не мержить** |
| [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108) | **open** | dashboard MVP в main через [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224); follow-ups возможны | Не путать с закрытием эпика |
| [#227](https://github.com/ca11mebaraka/jazz-scribe/issues/227) | **open** | onboarding audit protocol | Refs [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226); **не** Closes #226 |
| [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) | **open** | — | Постоянный `[AUDIT]` журнал; не закрывать |

### Open — без активного merge-ready PR / в приёмке
| ID | GitHub | Notes |
|----|--------|-------|
| [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) | **open** | Bug ASR lag / живой ASR на Windows — **открыт**; не выдавать за закрытый. Field/live verification на ноутбуке владельца ещё нужна |
| macOS MVP [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) | PR **open** / draft | Упаковка zip+shell / paths / combined — **не в main**; [#250](https://github.com/ca11mebaraka/jazz-scribe/issues/250) — rebase + приёмка M3; #211 **не мержить** |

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
| ASR GigaAM v4 INT8 / Silero ONNX | Docs-оценка [#248](https://github.com/ca11mebaraka/jazz-scribe/pull/248) на main; **product default не менялся** (остаётся GigaAM v2) |
| Authenticode / code signing | Release даёт SHA256SUMS, не `signtool` |
| LLM ≥3B hybrid | Кандидат на улучшение protocol quality |
| Long-form ASR gap | pause-snap promoted; gap полностью не закрыт |

### Audit findings (независимый аудит Dot)
Протокол: [`AUDIT_PROTOCOL.md`](../AUDIT_PROTOCOL.md). Индекс: [`docs/audit/`](audit/).  
Постоянный журнал (не закрывать): [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226).  
| Finding | GitHub | Remediatия | Статус |
|---------|--------|------------|--------|
| [#235](https://github.com/ca11mebaraka/jazz-scribe/issues/235) JS-LLM-0001 | **open** | fix в main [#245](https://github.com/ca11mebaraka/jazz-scribe/pull/245) | Код исправлен; **ждёт VERIFIED у Dot** — не `Closes` |
| [#236](https://github.com/ca11mebaraka/jazz-scribe/issues/236) JS-TEST-0002 | **open** | fix в main [#246](https://github.com/ca11mebaraka/jazz-scribe/pull/246) | Код исправлен; **ждёт VERIFIED у Dot** — не `Closes` |

Закрытие finding: только Dot после `VERIFIED` / `FALSE_POSITIVE` / `RISK_ACCEPTED`; remediation PR → `Refs`, не `Closes`.

### Tracker process
См. [`docs/tracker-process-ru.md`](tracker-process-ru.md).  
Правило закрытия: implementation issue закрывает исполнитель **сразу при merge PR** со ссылкой на PR; `[DONE]` в заголовке запрещён; probe-issues только по поручению владельца.  
Audit findings — исключение (см. выше и протокол §7).

## Не проверено в сверке
- Полевые цифры ASR latency на reference Windows laptop (#55 harness в main; цифры владельца — отдельно) и live AudioWorklet на реальной конференции (#56 код в main).
- Живой ASR lag / Anton track (#59) на актуальном tip — **не** закрыт документально.
- macOS zip на MacBook Air M3 (#208/#209/#211 не в main).
- `CHANGELOG.md` / `docs/release-notes/v0.1.36-ru.md` — блок 4 релизного PR (не выдавать за готовые, пока не заполнены).

## Customer blockers (кратко)
| Item | Status (док, не issue-state) |
|------|------------------------------|
| Test room / `JAZZ_SDK_KEY` | Через secrets / session env only |
| SDK text chat | Product path через chatPlugin; `/scribe` команды — в main (#61 closed) |
| Jev / TypeSafe | `TYPESAFE_API_KEY`; gate обязателен для релизов; #114 closed |
| Живой ASR Windows (#59) | Open — не customer-ready «исправлено» без VERIFIED field |
