# LLM protocol verification (local CPU, Europe/Moscow)

- Branch: `cursor/llm-protocol-local-ab63`
- Issue: #23
- Date/time (MSK): 2026-12-05 00:56-01:00
- Provider: `openai_compatible` (localhost)
- Runtime: portable Ollama in user profile (no admin)
- Model: `qwen2.5:1.5b-instruct`

## Inputs

1. Real transcript:
   - `docs/verification/live-asr-whisper-2026-12-05/live-asr-whisper-1/transcript.md`
   - `docs/verification/live-asr-whisper-2026-12-05/live-asr-whisper-1/participants.json`
2. Synthetic long RU:
   - `testdata/protocol/golden/g03_long_ru/transcript.txt`
   - `testdata/protocol/golden/g03_long_ru/participants.json`

## Results

| Case | Wall time | `meta.elapsed_ms` | decisions | action_items | open_questions | mode |
|---|---:|---:|---:|---:|---:|---|
| live-real | 15055 ms | 15055 | 0 | 0 | 1 | full |
| synthetic-long-ru | 25382 ms | 25382 | 1 | 2 | 1 | full |

## Quality notes

- Real transcript очень короткий (5 строк, шумный ASR), поэтому корректно получились summary+question без выдуманных поручений.
- На синтетическом длинном русском модель извлекла:
  - 1 решение;
  - 2 поручения с owner/deadline;
  - 1 открытый вопрос.
- Структурированный JSON валиден; при ошибках парсинга/валидации действует fallback на extractive.

## Conclusion

Локальный LLM-путь на CPU рабочий и воспроизводимый без админ-прав, с приемлемым временем на компактной модели.
