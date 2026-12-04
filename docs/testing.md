# Testing strategy

Цель: надёжный пайплайн на Windows CPU без живой встречи в каждом PR, плюс отдельный приёмочный контур на тестовой комнате.

## Layers

| Layer | What | When |
|-------|------|------|
| Unit | Сегментация, writers, config parsing, LLM prompt assembly, pure functions | Every PR (M2+) |
| Fixtures | Записанные PCM/события/эталонные транскрипты **без** конфиденциальных данных | ASR/NLP regressions |
| Room simulator | Имитатор моста: synthetic roster + PCM → pipeline без SaluteJazz | Integration CI |
| Windows CI | `windows-latest`: install, lint, tests, later packaging smoke | Every PR |
| Live room acceptance | Реальная тестовая комната SaluteJazz | Manual / scheduled; **pending** dedicated test room |

## Current state (M2)

- Unit: transport framing, roster/store, pipeline crash-flush.
- Room simulator: `python -m jazz_scribe simulate` / `jazz_scribe.simulator.build_demo_meeting_lines`.
- Mock ASR for CI (no model download). Real engines (GigaAM / faster-whisper) — follow-up behind `AsrEngine`.
- Live SaluteJazz — still **pending** test room (#4).

## Fixtures guidelines

- Только синтетика или добровольно записанные образцы без ПДн.
- Не коммитить длинные сырые записи встреч; держать короткие клипы в `tests/fixtures/` при необходимости.
- Эталоны для WER и качества протокола версионируются рядом с метриками.

## Room simulator

Совместим с IPC v1 (`docs/architecture/ipc.md`): synthetic roster + PCM → pipeline без Web SDK.

## Live acceptance (pending test room)

Чек-лист (черновик):

1. Бот виден в комнате под disclosure-именем.
2. Два+ участника → раздельные реплики в `transcript.*`.
3. Join/leave отражены в `events.jsonl`.
4. После окончания — непустой `protocol.md` (или корректный режим `llm=none`).
5. Повторный запуск не требует админ-прав; секреты только из локального config.

Блокер: доступ к стабильной тестовой комнате SaluteJazz у команды QA.

## Quality bars (targets, refined in M1 spikes)

- ASR: WER на русском тестовом наборе; RTF с запасом при N одновременных говорящих.
- Protocol: структурированные поля (решения, owners, due) на эталонных транскриптах.
- Reliability: падение процесса не теряет уже сброшенный на диск транскрипт.
