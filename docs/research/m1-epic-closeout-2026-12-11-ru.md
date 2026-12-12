# Epic M1 — краткий closeout (2026-12-11)

Issue: [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3).  
Сверка: `main` @ `9a60687`, пакет **0.1.33**, релиз [v0.1.33](https://github.com/ca11mebaraka/jazz-scribe/releases/tag/v0.1.33).  
Полный аудит архитектора (store): `internal/epic-m1-audit-task35-ru.md` (не коммитится в git).

## Вердикт

Критерии приёмки M1 (spike + ADR + live room) **выполнены**. Чеклист в теле #3 устарел (`[ ]` / «ожидают комнату»).

## A1–A6 (сводка)

| ID | Статус | Доказательства |
|----|--------|----------------|
| A1 SaluteJazz | ✅ | [`salutejazz-connection.md`](salutejazz-connection.md), [ADR-0001](../adr/0001-salutejazz-connection.md), PR [#5](https://github.com/ca11mebaraka/jazz-scribe/pull/5) |
| A2 ASR CPU | ✅ | [`asr-cpu.md`](asr-cpu.md), [ADR-0002](../adr/0002-asr-on-cpu.md) → superseded [0007](../adr/0007-gigaam-ru-auto.md) |
| A3 LLM | ✅ | [`llm-layer.md`](llm-layer.md), [ADR-0003](../adr/0003-llm-provider-layer.md) |
| A4 Windows packaging | ✅ | [`windows-packaging.md`](windows-packaging.md), [ADR-0004](../adr/0004-windows-portable-packaging.md); zip в v0.1.33 |
| A5 Language | ✅ | [ADR-0005](../adr/0005-implementation-language.md) |
| A6 Live room | ✅ | [#4](https://github.com/ca11mebaraka/jazz-scribe/issues/4) closed; [`live-join-report-2026-12-04.md`](../verification/live-join-report-2026-12-04.md) |

## Follow-up (не блокеры закрытия #3)

Состояние tracker на 2026-12-11 (живое):

| Issue | Тема | GitHub |
|-------|------|--------|
| [#53](https://github.com/ca11mebaraka/jazz-scribe/issues/53) | Portable Ollama + GigaChat Windows verify | **open** (PR [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215)) |
| [#54](https://github.com/ca11mebaraka/jazz-scribe/issues/54) | SDK local bot flag | **closed** (merged [#214](https://github.com/ca11mebaraka/jazz-scribe/pull/214)) — в аудите M1 ошибочно значилось open |
| [#55](https://github.com/ca11mebaraka/jazz-scribe/issues/55) | ASR latency field numbers | **open** (PR [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217)) |
| [#56](https://github.com/ca11mebaraka/jazz-scribe/issues/56) | AudioWorklet | **open** (PR [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220)) |

## Не проверено в closeout-доках

- Повторный live join / PS 5.1 / field laptop в этой среде  
- Значения секретов комнаты / SDK key  
