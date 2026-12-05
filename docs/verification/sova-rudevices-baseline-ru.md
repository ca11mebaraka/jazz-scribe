# Baseline: SOVA RuDevices (реальная речь, T5)

Дата: 2026-12-05 (Europe/Moscow).  
Релиз опоры: **v0.1.20**.  
Датасет: [`bond005/sova_rudevices`](https://huggingface.co/datasets/bond005/sova_rudevices).  
Манифест выборки: [`evals/corpora/sova_rudevices/manifest.json`](../../evals/corpora/sova_rudevices/manifest.json).  
Baseline JSON: [`evals/baselines/sova-rudevices-real-speech.json`](../../evals/baselines/sova-rudevices-real-speech.json).  
Кандидаты: [`sova-gigaam-candidates-2026-12-05/`](sova-gigaam-candidates-2026-12-05/).

## Карточка датасета

| Поле | Значение |
|------|----------|
| Лицензия | **CC BY 4.0** (атрибуция SOVA.ai / Zubarev, Moskalets) |
| Объём (полный) | ~100 ч / 85 750 примеров / ~10.7 ГБ на Hub |
| Сплиты HF | train 81 607 (~82.4 ч), validation 5 835 (~5.9 ч), test 5 799 (~5.8 ч) |
| Формат | Parquet; поля `audio` (WAV bytes, 16 kHz) + `transcription` |
| Ограничения | Не пытаться идентифицировать дикторов; голоса — пожертвованные |
| Распространение | CC BY 4.0 разрешает; в git кладём только манифест (id+sha256), не аудио (~8.4 МиБ на subset) |

## Наша выборка

| Параметр | Значение |
|----------|----------|
| Alias / id | `sova` → `sova_rudevices` |
| Tier | **5** (реальная разговорная RU речь) |
| Tags | `real`, `sova`, `rudevices`, `conversational`, `external` |
| Seed | `20261205` |
| N | 80 коротких реплик (1–6 с, 2–18 слов) |
| Длительность subset | **262.59 с** (~4.4 мин) |
| Пороги T5 | `max_wer=0.55`, `max_cer=0.35` (`config/evals.toml`) |
| Кеш аудио | `$JAZZ_SCRIBE_HOME/corpora/sova_rudevices/audio/` |

```bash
pip install -e ".[evals-corpora,asr-whisper,asr-gigaam]"
jazz-scribe evals fetch-corpus sova
jazz-scribe selftest --mode offline --corpus sova_rudevices \
  --asr gigaam --asr-model v2_rnnt --out-dir evals/runs/sova-gigaam
```

## Baseline (CPU cloud, v0.1.20)

| Engine | Model | Polish | WER | CER | RTF | Peak RSS | empty_hyp |
|--------|-------|:------:|----:|----:|----:|---------:|----------:|
| faster-whisper | medium | ON | **0.352** | 0.281 | 0.73 | ~3.3 ГБ | 13/80 |
| faster-whisper | medium | OFF | 0.394 | 0.333 | 0.65 | ~3.9 ГБ | 18/80 |
| faster-whisper | large-v3-turbo | ON | 0.455 | 0.374 | 0.87 | ~4 ГБ | 20/80 |
| **GigaAM** | **v2_rnnt** | ON | **0.093** | **0.055** | **0.062** | ~2.0 ГБ | **4/80** |

Замечания:

1. Polish на реальной речи **не ухудшает** medium и нейтрален для GigaAM → default ON сохранён.
2. GigaAM — основной RU-движок при `asr=auto` + установленном `[asr-gigaam]` (v0.1.20; **portable zip с v0.1.21**); Whisper — fallback / non-RU (`balanced`→`medium`).
3. Profile ids: **`v2_ctc` / `v2_rnnt`** (legacy `e2e_*` в пакете `gigaam` не существуют).
4. Nightly: optional `include_sova`, `continue-on-error`.

## Дальше

1. SOVA как secondary gate рядом с golden T0–T1.
2. Реальные IT-meeting WAV для jargon/EN (synthetic hard_terms ненадёжен).
3. Live chunk join после смены RU-default.
