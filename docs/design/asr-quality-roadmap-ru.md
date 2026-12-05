# Roadmap: качество ASR (локальный CPU)

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **measurements + product defaults (v0.1.21 portable GigaAM)**.  
Релиз опоры: **v0.1.21** (0.1.20 RU-first auto + Windows zip ships `[asr-gigaam]`; Whisper balanced→medium).  
Эпик: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`evals-baseline-0.1.17-ru.md`](../verification/evals-baseline-0.1.17-ru.md), [`asr-polish-0.1.19-ru.md`](../verification/asr-polish-0.1.19-ru.md), [`sova-rudevices-baseline-ru.md`](../verification/sova-rudevices-baseline-ru.md).  
Измерения: [`asr-quality-candidates-2026-12-05/`](../verification/asr-quality-candidates-2026-12-05/), [`sova-gigaam-candidates-2026-12-05/`](../verification/sova-gigaam-candidates-2026-12-05/).

Оборудование заказчика: **Ryzen 7 3700X, без GPU**. Приоритет — локальные решения; облако опционально. Диаризация **вне scope** продукта (уже per-participant PCM).

## 1. Где теряется качество (по корпусам)

### 1.1 Synthetic golden (T0–T2) + polish 0.1.19

| Corpus | Tier | WER (medium raw→polish replay) | Главный вклад |
|--------|------|--------------------------------|---------------|
| `smoke_ru` | T0 | 0.0625 → **0.000** | термины/числа закрыты polish |
| `meeting_ru` | T1 | 0.278 → **0.093** | то же |
| `hard_terms_ru` | T2 | 0.920 → **0.800** | EN/code-switch на TTS; live empty_hyp на части VM |
| `fast_speech_ru` | T3 | ~1.0 | VAD / truncation |

### 1.2 Реальная речь — SOVA RuDevices (T5, 80 клипов)

| Engine | WER | CER | RTF (4 vCPU) | empty_hyp |
|--------|----:|----:|-------------:|----------:|
| FW medium + polish | 0.352 | 0.281 | 0.73 | 13/80 |
| FW turbo | 0.455 | 0.374 | 0.87 | 20/80 |
| **GigaAM v2_rnnt** | **0.093** | **0.055** | **0.062** | **4/80** |

Вывод: на разговорной RU речи GigaAM **существенно** сильнее Whisper medium/turbo и быстрее. Старый вердикт «GigaAM только optional fast-RU» снят SOVA-данными.

### 1.3 Типы ошибок (кратко)

- **Термины / бренды** — пост-глоссарий (v0.1.19).
- **Числа/даты** — нормализация слово↔цифра (v0.1.19); на SOVA polish **не ухудшает** medium (0.394→0.352).
- **VAD / empty_hyp** — Whisper чаще «глотает» короткие реплики; GigaAM устойчивее.
- **Жаргон EN на espeak** — оба движка слабы; не гейт для смены RU-default.
- **Склейка live-чанков** — отдельный класс; offline не закрывает.

## 2. Кандидаты и цена (обновлено SOVA 2026-12-05)

Хост: 4 vCPU cloud. Оценка RTF на 3700X: **≈0.55–0.70×** от таблиц.

| # | Кандидат | SOVA WER | smoke | meeting | RTF SOVA | Download / RSS | Вердикт |
|---|----------|---------:|------:|--------:|---------:|----------------|---------|
| A | Polish numbers+glossary | medium −0.04 | ✓ | ✓ | ~0 | 0 | **ON в 0.1.19** |
| B | **GigaAM v2_rnnt** (RU primary) | **0.093** | **0.00** | **0.20** | **0.06** | **~449 МиБ / ~2 ГБ** | **auto RU default 0.1.20** |
| C | FW medium low-mem | 0.352 | 0.28* | 0.28* | 0.73 | ~1.5 ГиБ / ~3.3 ГБ | fallback / portable |
| D | FW turbo | 0.455 | хуже | хуже | 0.87 | ~1.6 ГиБ / ~5 ГБ | не quality-default |
| E | short initial_prompt | 0.396 | риск | — | ≈ | 0 | не default |
| F | beam=1 medium | 0.562 | — | — | 0.77 | — | на SOVA хуже |
| G | Silero vs energy | FW хуже; GigaAM = | — | — | ≈ | — | energy OK |
| H | Ollama post | — | — | — | +LLM | +RAM | opt-in позже |

\* Live fixture прогон 0.1.20 на этой VM (дисперсия TTS); polish replay golden — см. 0.1.19.

### 2.1 Ранг «выигрыш / цена» (актуально)

| Ранг | Эксперимент | Вердикт |
|------|-------------|---------|
| **A** | Polish (числа + глоссарий) | Сделано (0.1.19), держать ON |
| **B** | GigaAM RU-first + Whisper EN/fallback | **Сделано (0.1.20)** при установленном `[asr-gigaam]` |
| **C** | Калибровка empty_hyp / live chunk joins | Следующий рычаг |
| **D** | Реальные длинные meeting WAV заказчика | Подтвердить longform-чанки GigaAM |
| **E** | Ollama / larger Whisper | Отложить |

## 3. План цикла (после 0.1.20)

| Шаг | Рычаг | Promote, если |
|-----|-------|---------------|
| 0 | SOVA + golden regress gate в nightly | нет роста WER на SOVA GigaAM / smoke |
| 1 | Live chunk join / attribution | live smoke без расползания сегментов |
| 2 | hard_terms на реальном IT-аудио (не espeak) | честный EN/jargon gate |
| 2b | Opt-in jargon packs ([`jargon-sets-ru.md`](jargon-sets-ru.md)) | SOVA не хуже; replace-pairs OK; затем решать default |
| 3 | (opt) Ollama correction | без выдуманных поручений |

## 4. Сводка измерений SOVA/GigaAM

Полная таблица: [`sova-gigaam-candidates-2026-12-05/README.md`](../verification/sova-gigaam-candidates-2026-12-05/README.md).

Long concat (~64 s / ~121 s): GigaAM WER **0.17 / 0.15**, FW medium **0.37 / 0.58**.

## 5. Выводы для заказчика

1. На **реальной RU** (SOVA) GigaAM v2_rnnt ≈ **3.8× лучше** medium по WER и ≈ **12× быстрее** по RTF.
2. Polish 0.1.19 на SOVA **безопасен** (medium улучшается; GigaAM нейтрален).
3. Turbo и beam=1 на SOVA **не** улучшают качество.
4. Дефолт продукта: `asr=auto`, язык `ru` → GigaAM если установлен, иначе Whisper; `en` → Whisper. Portable zip без gigaam остаётся на Whisper.
5. Download GigaAM ~**450 МиБ**, RSS ~**2 ГБ** — комфортно для 3700X (16–32 ГБ RAM).
6. IT-жаргон на synthetic TTS по-прежнему слабое место обоих движков; нужен реальный jargon set.
7. Live-склейка чанков — следующий приоритет качества.

## 6. Сделано в продукте

- v0.1.19: polish + raw_text.
- v0.1.20: GigaAM profile ids `v2_ctc`/`v2_rnnt`; `auto` RU-first; live default `auto`; portable chunking >25 s без pyannote.
