---
status: accepted
date: 2026-12-05
deciders:
  - Coordinator / customer (ASR quality after SOVA)
  - ASR engineer
consulted:
  - Packaging / Windows
  - QA / evals
tags:
  - asr
  - gigaam
  - auto
  - russian
supersedes: "0002"
---

# ADR 0007: GigaAM default for RU and `asr=auto` selection

## Context and Problem Statement

ADR-0002 предлагал GigaAM-v3 + Silero и позже зафиксировал customer turbo (faster-whisper `large-v3-turbo`) как primary. После измерений на **SOVA RuDevices** и появления portable `[asr-gigaam]` (v0.1.20–0.1.21) фактический продуктовый default изменился.

Нужно зафиксировать: какой движок выбирает `auto`, какие model id GigaAM/Whisper по профилям, какой VAD default.

## Decision Drivers

- WER на реальной русской речи (SOVA) важнее синтетического turbo-bench.
- Portable zip должен реально поднимать GigaAM без ручного `pip`.
- CLI CI default остаётся `mock` (быстро, без весов).
- Legacy ids `e2e_*` в пакете `gigaam` невалидны.

## Considered Options

1. Оставить Whisper turbo primary (ADR-0002 customer section).
2. **RU → GigaAM first; Whisper medium как fallback balanced; turbo только quality.**
3. Только GigaAM, без Whisper.

## Decision Outcome

**Chosen: option 2.** Status: **accepted**. ADR-0002 → **superseded**.

### Engine selection (`asr/factory.py`)

| `asr` | Поведение |
|-------|-----------|
| `auto` + language `ru*` | GigaAM → faster_whisper → mock (если оба ImportError) |
| `auto` + non-RU | faster_whisper → GigaAM → mock |
| явный `gigaam` / `faster_whisper` | без тихого fallback при ImportError |
| `mock` | CI / simulate default |

Продуктовый `live` default engine: **`auto`**.

### Profile → model

| Profile | GigaAM | Whisper fallback |
|---------|--------|------------------|
| `fast` | `v2_ctc` | `small` |
| `balanced` | `v2_rnnt` | `medium` |
| `quality` | `v2_rnnt` | `large-v3-turbo` |

### VAD

Default **`energy`**. Silero — opt-in (`--vad silero` + `JAZZ_SILERO`), не продуктовый default.

### Consequences

- Positive: RU quality path совпадает с SOVA/GigaAM evidence; RAM balanced ниже turbo.
- Negative: первый RU-запуск качает ~449 МиБ; нужен `[asr-gigaam]` в portable (с 0.1.21).
- Follow-up: держать ADR-0002 как исторический superseded; research docs могут содержать старые id — помечать устаревшими.

## Evidence

- Code: `src/jazz_scribe/asr/factory.py`, `asr/config.py`, `packaging/models.manifest.json`
- Releases: CHANGELOG 0.1.20, 0.1.21
- Verification: `docs/verification/sova-gigaam-candidates-2026-12-05/`, `docs/verification/v0.1.21-gigaam-portable-ru.md`
