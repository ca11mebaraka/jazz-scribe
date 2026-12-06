# Roadmap: качество ASR (локальный CPU)

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **measurements + product defaults (v0.1.21) + night SOVA hillclimb**.  
Релиз опоры: **v0.1.21** (RU-first GigaAM; Whisper balanced→medium; particle polish).  
Эпик: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`evals-baseline-0.1.17-ru.md`](../verification/evals-baseline-0.1.17-ru.md), [`asr-polish-0.1.19-ru.md`](../verification/asr-polish-0.1.19-ru.md), [`sova-rudevices-baseline-ru.md`](../verification/sova-rudevices-baseline-ru.md).  
Измерения: [`asr-quality-candidates-2026-12-05/`](../verification/asr-quality-candidates-2026-12-05/), [`sova-gigaam-candidates-2026-12-05/`](../verification/sova-gigaam-candidates-2026-12-05/), [`sova-asr-hillclimb-2026-12-05/`](../verification/sova-asr-hillclimb-2026-12-05/).

Оборудование заказчика: **Ryzen 7 3700X, без GPU**. Приоритет — локальные решения; облако опционально. Диаризация **вне scope** продукта (уже per-participant PCM).

## 1. Где теряется качество (по корпусам)

### 1.1 Synthetic golden (T0–T2) + polish 0.1.19

| Corpus | Tier | WER (medium raw→polish replay) | Главный вклад |
|--------|------|--------------------------------|---------------|
| `smoke_ru` | T0 | 0.0625 → **0.000** | термины/числа закрыты polish |
| `meeting_ru` | T1 | 0.278 → **0.093** | то же |
| `hard_terms_ru` | T2 | 0.920 → **0.800** | EN/code-switch на TTS; live empty_hyp на части VM |
| `fast_speech_ru` | T3 | ~1.0 | VAD / truncation |

### 1.2 Реальная речь — SOVA RuDevices (T5, **160** клипов, schema 2)

| Engine | WER | CER | RTF (4 vCPU) | empty_hyp |
|--------|----:|----:|-------------:|----------:|
| FW medium + polish | 0.298 | 0.216 | 0.52 | 19/160 |
| **GigaAM + kto/почему particle polish** | **0.052** | **0.024** | **0.075** | **2/160** |
| GigaAM v2_rnnt + quiet-clip gain before VAD | 0.055 | 0.024 | 0.069 | 2/160 |
| GigaAM v2_rnnt + declined particle polish | 0.079 | 0.052 | 0.067 | 7/160 |
| GigaAM v2_ctc | 0.131 | 0.065 | 0.046 | 9/160 |

Выборка: core 80 (v1 ids) + strata numbers/fast/noisy/long. Аудио вне git.  
Вывод: GigaAM ≈ **5× лучше** medium по WER и ≈ **7–9× быстрее** по RTF.

### 1.3 Типы ошибок (кратко)

- **Термины / бренды** — пост-глоссарий (v0.1.19); jargon packs opt-in (отдельный воркер).
- **Числа/даты** — нормализация слово↔цифра; teens/тысяч расширены; ambiguous «двадцать три» не трогаем.
- **Частицы с дефисом** — base + declined `какой-/какие-то` / `-нибудь`, затем `кто/что-нибудь` + `почему-/куда-то` (SOVA 0.097→0.052 WER).
- **VAD / empty_hyp** — soft preamp before EnergyVad (`boost_quiet_pcm16`) поднимает RMS≲0.01 речь; SOVA empty 7→2, WER 0.079→0.055; silero не нужен.
- **Longform chunk joins** — 20 s/0 overlap лучше 25 s+overlap; дефолт не менять.
- **Жаргон EN на espeak** — не гейт для RU-default.
- **Склейка live-чанков** — отдельный класс; offline longform только частично.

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
| **C** | Quiet-clip gain before VAD | **Сделано** (SOVA 0.079→0.055); дальше live joins |
| **D** | Реальные длинные meeting WAV заказчика | Подтвердить longform-чанки GigaAM |
| **E** | Ollama / larger Whisper | Отложить |

## 3. План цикла (после night hillclimb)

| Шаг | Рычаг | Promote, если |
|-----|-------|---------------|
| 0 | SOVA n=160 + golden regress в nightly | нет роста WER на SOVA GigaAM / smoke |
| 0b | Particle polish (base + declined + kto/почему) | **сделано** (SOVA 0.097→0.052, golden OK) |
| 1 | Quiet-clip soft gain before VAD | **сделано** (SOVA 0.079→0.055, empty 7→2, golden OK) |
| 2 | Live chunk join / attribution | live smoke без расползания сегментов |
| 3 | hard_terms на реальном IT-аудио (не espeak) | честный EN/jargon gate |
| 3b | Opt-in jargon packs ([`jargon-sets-ru.md`](jargon-sets-ru.md)) | SOVA не хуже; затем решать default |
| 4 | GigaAM v3 (когда появится в пакете) | SOVA+longform выигрыш, RSS ок |
| 5 | (opt) Ollama correction | без выдуманных поручений |

**Не promote (измерено):** chunk 25 s+overlap; chunk 15/1, 20/2, 30/0; Energy-VAD span ASR; Silero default; v2_ctc as balanced; Whisper beam≠3 / temp>0; AGC/HP80/pre-emphasis/VAD-RMS as default (channel/long-gap 2026-12-06: <0.5 pp or worse).

## 4. Сводка измерений SOVA/GigaAM

Полная таблица: [`sova-gigaam-candidates-2026-12-05/README.md`](../verification/sova-gigaam-candidates-2026-12-05/README.md).

Long concat (~64 s / ~121 s): GigaAM WER **0.17 / 0.15**, FW medium **0.37 / 0.58**.  
Looped ≥20 min (1202 s): GigaAM long WER **0.107** vs per-clip **0.072** (Δ +3.5 pp); RSS +716 MB once, no per-loop leak — [`robustness/`](../verification/sova-asr-hillclimb-2026-12-05/robustness/).

Channel (dev n=80): clean **0.072**; worst **reverb RT0.7 = 0.134** (+6.1 pp); SNR10 ~0.11–0.12; telephony +0.8 pp; Opus ~flat.

## 5. Выводы для заказчика

1. На **реальной RU** (SOVA n=160) GigaAM v2_rnnt ≈ **5× лучше** medium по WER и ≈ **7–9× быстрее** по RTF.
2. Particle polish (склонения + kto/почему) даёт **0.097→0.052 WER**; quiet-clip gain before VAD — **0.079→0.055**, empty 7→2; golden без регрессии.
3. Beam≠3, temp>0, Silero, chunk 25 s+overlap — **не** улучшают (longform overlap регрессит).
4. Дефолт: `asr=auto`, `ru` → GigaAM v2_rnnt; Whisper medium fallback; longform chunk **20 s / overlap 0.5 / pause-snap ±1 s** ([ADR-0015](../adr/0015-gigaam-pause-snap-longform.md)).
5. GigaAM v3 в текущем пакете **нет**; отдельной punct-модели нет.
6. Download GigaAM ~**450 МиБ**, RSS ~**2 ГБ** — комфортно для 3700X; long 20 min peak ~**4.8 ГБ** на этой VM.
7. Канал: шум/реверб бьют сильнее телефонии/Opus; дешёвые AGC/HP/pre-emphasis/VAD — **без promote** (<0.5 pp sealed).
8. Следующее: live chunk join / attribution, реальный IT jargon audio.

## 6. Сделано в продукте

- v0.1.19: polish + raw_text.
- v0.1.20: GigaAM profile ids `v2_ctc`/`v2_rnnt`; `auto` RU-first; live default `auto`; portable chunking >25 s без pyannote.
- v0.1.21: portable GigaAM; Whisper balanced→medium.
- Night 2026-12-05: SOVA schema 2 (n=160); particle polish; configurable chunk/beam/temp knobs (defaults unchanged except polish).
- Night follow-up: declined particle polish (`какой-/какие-то`, `-нибудь`) — SOVA **0.079** WER.
- Night follow-up: quiet-clip soft gain before VAD — SOVA **0.055** WER, empty **2/160**.
- Night follow-up: `кому-/что-нибудь`, `почему-/куда-то` particles — SOVA **0.052** WER (polish-only).
- Night 2026-12-06: channel robustness harness + docs; **no** new audio defaults (levers <0.5 pp sealed).
- Night 2026-12-06: long-gap analysis — fixed chunk 20/0 best among *fixed* levers; clamp ≤25 s; WER watch pin 0.052. Same night: pause-snap ±1 s + 0.5 s overlap promoted (−1.16 pp @ ~20 min; sealed 0.034).
