# Audit baseline — traceability

База для независимого аудита. Только **реальные** ссылки на текущие источники в `ca11mebaraka/jazz-scribe`.  
Отсутствие источника → **`UNMAPPED`** (не выдумывать).  
Снимок ссылок привязан к `main` SHA `9a4432d69cb14e29a6a13e32faad325fd754afe4` (v0.1.33), если не указано иное.

## Протокол и процесс

| Ref | Immutable / path |
|-----|------------------|
| Audit protocol v1.0 | [`AUDIT_PROTOCOL.md`](../../AUDIT_PROTOCOL.md) (корень; onboarding PR) |
| Tracker process | [`docs/tracker-process-ru.md`](../tracker-process-ru.md) |
| Contributing / DoD | [`CONTRIBUTING.md`](../../CONTRIBUTING.md) |
| Privacy | [`docs/privacy.md`](../privacy.md) |
| Testing / coverage floors | [`docs/testing.md`](../testing.md) (global 70%, critical ≥85%; Node c8 по конфигу) |
| Architecture snapshot | [`docs/architecture/README.md`](../architecture/README.md) |
| ADR index | [`docs/adr/README.md`](../adr/README.md) |

## Accepted ADR (канон решений)

Permalink base: `https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/`

| ID | Title | Status | Link |
|----|-------|--------|------|
| 0001 | SaluteJazz join / per-participant audio | accepted (with follow-ups) | [0001](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0001-salutejazz-connection.md) |
| 0002 | Default CPU ASR (historical) | **superseded by 0007** | [0002](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0002-asr-on-cpu.md) |
| 0003 | LLM provider layer + protocol JSON | accepted | [0003](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0003-llm-provider-layer.md) |
| 0004 | No-admin portable Windows packaging | accepted | [0004](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0004-windows-portable-packaging.md) |
| 0005 | Python + JS/Chromium bridge | accepted | [0005](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0005-implementation-language.md) |
| 0006 | IPC v1.1 control channel | accepted | [0006](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0006-ipc-v1.1-control-channel.md) |
| 0007 | GigaAM RU default + `asr=auto` | accepted | [0007](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0007-gigaam-ru-auto.md) |
| 0008 | Post-ASR polish | accepted | [0008](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0008-asr-polish-pipeline.md) |
| 0009 | SOVA secondary eval gate | accepted | [0009](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0009-sova-secondary-gate.md) |
| 0010 | Jev protocol judge | accepted | [0010](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0010-jev-protocol-judge.md) |
| 0011 | Direct push to `main` on PR 403 | accepted | [0011](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0011-direct-push-main.md) |
| 0012 | Protocol default rules vs hybrid | accepted | [0012](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0012-protocol-default-rules-vs-hybrid.md) |
| 0013 | Probe-v5 sealed after ITN contamination | accepted | [0013](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0013-probe-v5-sealed-after-itn-contamination.md) |
| 0014 | Honest protocol baseline and defaults | accepted | [0014](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0014-protocol-honest-baseline-and-defaults.md) |
| 0015 | GigaAM longform pause-snap | accepted | [0015](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0015-gigaam-pause-snap-longform.md) |
| 0016 | Release channels full + logic | accepted | [0016](https://github.com/ca11mebaraka/jazz-scribe/blob/9a4432d69cb14e29a6a13e32faad325fd754afe4/docs/adr/0016-release-channels-full-logic.md) |

## Product / acceptance sources in-repo

| Topic | Source | Notes |
|-------|--------|-------|
| Live acceptance checklist | [`docs/testing.md`](../testing.md) § Live acceptance | Operational criteria |
| Live operator runbook | [`docs/live-operator-runbook-ru.md`](../live-operator-runbook-ru.md) | Operator path |
| Use-case catalog | [`docs/test-cases-use-cases-ru.md`](../test-cases-use-cases-ru.md) | Manual/auto cases |
| Windows portable packaging | ADR-0004 + [`docs/runbook/release-windows-ru.md`](../runbook/release-windows-ru.md) | |
| No-admin Windows DoD | [`CONTRIBUTING.md`](../../CONTRIBUTING.md) Definition of Done | |
| Coverage / CI floors | [`docs/testing.md`](../testing.md) Layers | Python 70% / critical 85%; Windows CI required |
| Central audit journal | [#226](https://github.com/ca11mebaraka/jazz-scribe/issues/226) | Permanent; never close in normal ops |

## UNMAPPED / подтверждённые пробелы

| Gap | Статус |
|-----|--------|
| Единый исходный документ «ТЗ» вне ADR/issues | **UNMAPPED** — в репо нет отдельного канонического ТЗ-файла; требования в ADR / issues / docs. Не синтезировать. |
| Полный реестр owner decisions вне GitHub/ADR | **UNMAPPED** — только то, что в accepted ADR / issue comments. |
| Private vulnerability reporting (§10 / §11) | **Выключен** (`GET .../private-vulnerability-reporting` → `enabled: false`; нет `SECURITY.md`). Альтернативный приватный канал владельца из onboarding **не проверялся**. |
| Автозапуск Cursor (§3.3 / §9) | **Не работает как готовый контур** — Automation для репо не проверена; нет subscribe на issues; нет Actions на issues. Пока **`trigger: manual`**. Детали: store `internal/audit-trigger-feasibility-ru.md`. |
| Cursor App `issues:write` / `actions:write` | **Фактически нет** на токене установки (comment/dispatch → 403). ACK в #226 от бота недоступен без действия владельца. |
| Канал записи Dot → GitHub Issues | **Не проверен** на учётках Dot (ChatGPT connector официально read-only). |
| Активность Dot | Без ACK/evidence не утверждать. |
| Первый реальный AUDIT RUN / finding | Ещё нет; фиктивные runs/findings запрещены. |

## Traceability matrix (начальная)

Компонент → ADR → evidence: заполняется по реальным AUDIT RUN. На инициализации строк с выдуманным охватом **нет**.

| Component | Requirement / ADR | Code / test evidence | Status |
|-----------|-------------------|----------------------|--------|
| — | — | — | awaiting first real AUDIT RUN |
