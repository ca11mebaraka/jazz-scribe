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

## M0 / current state

- Smoke: `tests/test_smoke.py` + `python -m compileall` / ruff в CI.
- Реальное покрытие ASR, моста и протокола — **M2+**.

## Fixtures guidelines

- Только синтетика или добровольно записанные образцы без ПДн.
- Не коммитить длинные сырые записи встреч; держать короткие клипы в `tests/fixtures/` при необходимости.
- Эталоны для WER и качества протокола версионируются рядом с метриками.

## Room simulator (planned)

Компонент, совместимый с контрактом Local Transport (PCM + events), чтобы Python pipeline тестировался без Web SDK. Контракт фиксируется ADR join-пути.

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
