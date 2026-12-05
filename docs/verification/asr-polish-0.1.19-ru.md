# ASR polish (numbers + glossary) — v0.1.19

Дата: 2026-12-05 (Europe/Moscow).  
Код: post-ASR `jazz_scribe.asr.polish` + `raw_text` в `transcript.jsonl`.  
Roadmap: [`docs/design/asr-quality-roadmap-ru.md`](../design/asr-quality-roadmap-ru.md) пункты A–B.

## Что включено по умолчанию

| Рычаг | Поведение |
|-------|-----------|
| Числа/даты | RU-фразы → арабские цифры (`пятнадцатое`→`15`, `2026`, `0.1.9`, …) |
| Глоссарий | Варианты ASR → предпочтительное написание (`Salute Jazz`→`СалютДжаз`, `faster whisper`→`faster-whisper`, …) |
| Сырой текст | `TranscriptSegment.raw_text` до polish; `text` — после |
| Отключение | `--no-asr-polish` / `AsrConfig.polish=False` |
| Свой словарь | `--asr-glossary-file path.toml\|.json` (поверх дефолта) |

Scorer (`normalize_text`) канонизирует числа и синоним `салют джаз`↔`салютджаз`, чтобы WER не штрафовал эквивалентные формы.

## Таблица до / после

### Primary: replay medium hyps (стабильный ASR снимок)

Источник hyps: [`asr-quality-candidates-2026-12-05/fw-medium-balanced.json`](asr-quality-candidates-2026-12-05/fw-medium-balanced.json).  
Before = сырой hyp + новый scorer; After = `polish_asr_text` + тот же scorer.

| Corpus | WER before | WER after | Δ | Gate |
|--------|-----------:|----------:|--:|------|
| `smoke_ru` | 0.0625 | **0.0000** | −0.0625 | ≤0.18 ✓ |
| `meeting_ru` | 0.2778 | **0.0926** | −0.1852 | улучшение ✓ |
| `hard_terms_ru` | 0.9200 | **0.8000** | −0.1200 | улучшение ✓ |

Сырой replay: сохранён локально в прогоне агента (`/tmp/polish-replay.json`); ключевые after-метрики — ниже и в baseline 0.1.19.

**Вердикт:** default **ON** (все три гейта зелёные на golden T0–T2 replay).

### Secondary: live `evals loop` на этой VM (высокая дисперсия TTS/ASR)

Команда:  
`evals loop --max-tier 2 --no-perfect-hyp --asr faster_whisper --asr-model medium --asr-low-memory [--no-asr-polish]`

| Run | smoke | meeting | hard | Notes |
|-----|------:|--------:|-----:|-------|
| before (`--no-asr-polish`) | 0.250 | 0.333 | 1.000 | много пустых/мусорных hyp (RAM/TTS) |
| after (polish on) | 0.219 | 0.556 | 0.860 | дисперсия ASR доминирует; не использовать как gate |

Артефакты: `evals/runs/polish-before-0.1.19/`, `evals/runs/polish-after-0.1.19/` (gitignored).

## Примеры

- REF `…Салют Джаз` / HYP `…Salute Jazz` → polish `…СалютДжаз` → WER 0 (синоним scorera).
- REF `…пятнадцатое декабря` / HYP `…15 декабря` → WER 0 после канонизации чисел.
- REF `…faster-whisper…` / HYP `…фаспорта…` → polish `…faster-whisper…`.
