# Architecture Decision Records (MADR)

Формат: [MADR](https://adr.github.io/madr/). Файлы: `NNNN-short-title.md`.  
Статусы: `proposed` → `accepted` | `rejected` | `superseded by NNNN`.

Значимые решения — **новым** ADR; тела `accepted` не переписываются молча (дополнения — новым ADR или явным supersede).

## Index

| ID | Title | Status |
|----|-------|--------|
| [0000](0000-template.md) | Template | — |
| [0001](0001-salutejazz-connection.md) | SaluteJazz join / per-participant audio (Web SDK); `JAZZ_SDK_KEY` | **accepted** (with follow-ups) |
| [0002](0002-asr-on-cpu.md) | Default CPU ASR (исторический draft: GigaAM-v3 / turbo) | **superseded by [0007](0007-gigaam-ru-auto.md)** |
| [0003](0003-llm-provider-layer.md) | LLM provider abstraction + protocol JSON | **accepted** |
| [0004](0004-windows-portable-packaging.md) | No-admin portable Windows packaging | **accepted** |
| [0005](0005-implementation-language.md) | Python pipeline + JS/Chromium bridge | **accepted** |
| [0006](0006-ipc-v1.1-control-channel.md) | IPC v1.1 duplex control channel (chat / scribe) | **accepted** |
| [0007](0007-gigaam-ru-auto.md) | GigaAM RU default + `asr=auto` + Whisper medium fallback | **accepted** |
| [0008](0008-asr-polish-pipeline.md) | Post-ASR polish (numbers + glossary, `raw_text`) | **accepted** |
| [0009](0009-sova-secondary-gate.md) | SOVA RuDevices as secondary eval gate (tier 5) | **accepted** |
| [0010](0010-jev-protocol-judge.md) | Jev protocol judge via Selectel `/decisions` | **accepted** |
| [0011](0011-direct-push-main.md) | Prefer PR; on 403 — direct push to `main` | **accepted** |
| [0012](0012-protocol-default-rules-vs-hybrid.md) | Protocol default: rules without endpoint, hybrid when local LLM is up | **accepted** |
| [0013](0013-probe-v5-sealed-after-itn-contamination.md) | Probe-v5 sealed after ITN contaminated probe-v4 | **accepted** |
| [0014](0014-protocol-honest-baseline-and-defaults.md) | Honest protocol baseline, defaults, customer decisions | **accepted** |
| [0015](0015-gigaam-pause-snap-longform.md) | GigaAM longform: pause-snap cuts + 0.5 s overlap | **accepted** |
| [0016](0016-release-channels-full-logic.md) | Каналы релизов full + logic, отпечаток path-size-v1 | **accepted** |
| [0017](0017-asr-gigaam-v4-ort-silero-assessment.md) | Оценка миграции GigaAM v4 INT8 + ORT + Silero (без смены дефолта) | **proposed** |

## Notes

- Live join / PCM / Whisper ASR: verified (2026-12-04+); см. `docs/verification/`.
- Архитектурный снимок v0.1.21+ (кандидат 0.1.22): [`docs/architecture/README.md`](../architecture/README.md).
- Оценка ASR migration (#47): [`../design/ASR_MIGRATION_ASSESSMENT.md`](../design/ASR_MIGRATION_ASSESSMENT.md), [`../architecture/ASR_TARGET_ARCHITECTURE.md`](../architecture/ASR_TARGET_ARCHITECTURE.md).
- Нумерация **без дыр**: 0001–0017 подряд (0000 = template).
- Ключ Studio: только env / gitignored file; ротация — [runbook](../runbook/README.md).
