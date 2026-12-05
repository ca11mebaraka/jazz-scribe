---
status: accepted
date: 2026-12-05
deciders:
  - Coordinator / evals
consulted:
  - Privacy
tags:
  - llm
  - jev
  - evals
  - protocol
---

# ADR 0010: Jev as opt-in protocol judge

## Context and Problem Statement

Нужен независимый judge качества протокола (action cover / hallucination / missing action) без подмены локального ASR-контура и без отправки реальных встреч в облако по умолчанию.

## Decision Drivers

- Локальные ASR/offline решения остаются primary.
- API TypeSafe/Selectel — `/aig/v1/decisions`, не chat-completions.
- Секрет `TYPESAFE_API_KEY` только из env/Secrets.
- Синтетические кейсы в репозитории.

## Considered Options

1. Judge через тот же LLM, что строит protocol.
2. **Отдельный Jev client + synthetic goldens; CLI `--jev`; skip без ключа.**
3. Обязательный cloud judge в CI.

## Decision Outcome

**Chosen: option 2.** Status: **accepted** (wave 1, v0.1.17+).

- Package `jazz_scribe/jev/`: config из `[jev]` в `config/evals.toml`, client POST decisions, score pass/fail/uncertain.
- Cases: `evals/jev/*.json` (synthetic only).
- `evals loop --jev`: additive gate; без ключа — skipped с `pass_` (не красный infra, если так сконфигурировано).
- Nightly может включать Jev при наличии секрета.
- GigaChat/remote protocol builder по-прежнему за `allow_cloud`; Jev — отдельный opt-in канал.

## Consequences

- Positive: независимая проверка структуры протокола; privacy-by-default.
- Negative: зависимость от Selectel; uncertain band трактуется консервативно как non-pass.
- Plan (не факт в коде): расширение кейсов на реальные анонимизированные протоколы — только с явного согласия.

## Evidence

- `src/jazz_scribe/jev/`, `evals/jev/`, `docs/design/jev-testing-ru.md`
- CHANGELOG 0.1.17
