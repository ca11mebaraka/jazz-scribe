---
status: accepted
date: 2026-12-05
deciders:
  - Evals / coordinator
consulted:
  - ASR
tags:
  - evals
  - sova
  - quality-gate
---

# ADR 0009: SOVA RuDevices as secondary ASR quality gate

## Context and Problem Statement

Golden корпусы T0–T1 (и расширенные T2–T4) синтетические/фикстурные. Для решений по движкам нужна реальная русская речь, но тяжёлый HF download и нестабильность сети не должны ломать CI promote.

## Decision Drivers

- Реальный WER для выбора GigaAM vs Whisper.
- CI остаётся быстрым и детерминированным (perfect-hyp / golden).
- Аудио не раздувает git.

## Considered Options

1. Сделать SOVA hard gate в каждом PR.
2. **Tier 5 external corpus; nightly best-effort; promote capped at tier 4.**
3. Только ручные ad-hoc бенчи без автоматизации.

## Decision Outcome

**Chosen: option 2.** Status: **accepted**.

- Корпус: HF `bond005/sova_rudevices`, sample n=160 (core 80 + strata), seed `20261205`; manifest в git; audio в `$JAZZ_SCRIBE_HOME/corpora/…`.
- CLI: `evals fetch-corpus sova`; offline selftest corpus `sova_rudevices` (tier 5, `golden=false`).
- `evals loop` promote/rollback: **`max_tier` default 4** — SOVA вне авто-promote.
- Nightly workflow: отдельный шаг SOVA с `continue-on-error: true` (не валит job как primary gate).
- Термин «secondary gate» — продуктовый: сигнал качества рядом с golden, не блокер merge.

## Consequences

- Positive: можно сравнивать движки на речи; git slim.
- Negative: без HF/сети SOVA пропускается; результаты зависят от выборки.
- Hypothesis / plan: ужесточение до hard gate — только после стабильного baseline и кэша в CI (сейчас не сделано).

## Evidence

- `src/jazz_scribe/selftest/external_corpora.py`, `config/evals.toml` tier.5
- `.github/workflows/evals-nightly.yml`
- `docs/verification/sova-rudevices-baseline-ru.md`
