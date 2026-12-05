---
status: accepted
date: 2026-12-05
deciders:
  - ASR / product
consulted:
  - Evals
tags:
  - asr
  - polish
  - postprocess
---

# ADR 0008: Post-ASR polish pipeline (numbers + glossary)

## Context and Problem Statement

Сырой ASR часто отдаёт числа словами и нестабильные написания терминов (СалютДжаз, WebRTC, …). Нужен лёгкий детерминированный постпроцесс без облака и без изменения engine.

## Decision Drivers

- Улучшить читаемость `transcript.md` и честный WER (scorer canonicalize).
- Сохранить сырой выход для отладки.
- Не смешивать с Whisper hallucination filters и с eval-only `yo_to_ye`.

## Considered Options

1. Только Whisper `initial_prompt` / glossary flags.
2. **Отдельный post-ASR polish: glossary → numbers; default ON.**
3. LLM-rewrite каждого сегмента.

## Decision Outcome

**Chosen: option 2.** Status: **accepted** (shipped v0.1.19+).

- Порядок: glossary (если включён) → numbers (если включены); master switch `polish` / CLI `--no-asr-polish`.
- `TranscriptSegment.raw_text` пишется, когда отличается от polished `text`.
- Defaults + файл `--asr-glossary-file` (TOML `[glossary]` / JSON); sample `config/asr_glossary.toml`.
- `--asr-glossary` (repeatable) остаётся **initial_prompt** для Whisper, не словарь polish.
- **ё→е не входит** в продуктовый polish (только selftest normalize / hillclimb lever).

## Consequences

- Positive: стабильные термины/даты; отладка через `raw_text`.
- Negative: ошибочная замена редкой омонимии чисел/терминов возможна — отключается флагом.
- Whisper `clean_asr_text` остаётся отдельным путём (анти-hallucination).

## Evidence

- `src/jazz_scribe/asr/polish.py`, `pipeline.py`, CHANGELOG 0.1.19
- `docs/verification/asr-polish-0.1.19-ru.md`
