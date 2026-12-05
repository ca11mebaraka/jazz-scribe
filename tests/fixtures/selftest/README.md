# Selftest corpus fixtures

Эталонные русские тексты для модуля самотестирования (`docs/design/selftest-ru.md`).

| Файл | Назначение |
|------|------------|
| `smoke_ru.json` | Быстрый smoke (числа, имена, термины) |
| `meeting_ru.json` | Решение / поручение / срок |
| `multi_speaker_ru.json` | Два спикера для атрибуции |

Правила:

- Без персональных данных реальных людей (имена вымышленные).
- Опциональные WAV: `audio/<corpus_id>/<utterance_id>.wav` (16 kHz mono PCM).
- Генерация WAV: `python -m jazz_scribe.selftest.tts_cli --corpus smoke_ru` (espeak-ng / piper при наличии).
