# Selftest corpus fixtures

Эталонные русские тексты для модуля самотестирования
([`docs/design/selftest-ru.md`](../../../docs/design/selftest-ru.md),
[`autonomous-eval-loop-ru.md`](../../../docs/design/autonomous-eval-loop-ru.md)).

Синхронизированы с `src/jazz_scribe/selftest/fixtures/`.

| Файл | Tier | Golden | Назначение |
|------|------|--------|------------|
| `smoke_ru.json` | 0 | да | CI / live smoke |
| `meeting_ru.json` | 1 | да | Решение / поручение / числа / даты |
| `hard_terms_ru.json` | 2 | нет | ИТ / джаз / аббревиатуры / EN |
| `fast_speech_ru.json` | 3 | нет | Плотные длинные реплики |
| `multi_speaker_ru.json` | 4 | нет | Два спикера для атрибуции |
| `noise_ru.json` | 4 | нет | Речь при фоновом шуме / помехах |
| `interruptions_ru.json` | 4 | нет | Быстрые перебивания (pause ≤120 мс) |
| `three_speakers_ru.json` | 4 | нет | Три спикера, чередование |
| `five_speakers_ru.json` | 4 | нет | Пять спикеров, перекрытие / barge-in |

Метаданные JSON: `tier`, `tags`, `max_wer` / `max_cer`, `golden`.  
Пороги tier по умолчанию: `config/evals.toml`.

Правила:

- Без персональных данных реальных людей (имена вымышленные).
- Опциональные WAV: `audio/<corpus_id>/<utterance_id>.wav` (16 kHz mono PCM).
- Генерация WAV: `python -m jazz_scribe.selftest.tts_cli --corpus smoke_ru` (espeak-ng / piper при наличии; cloud TTS выключен по умолчанию).
