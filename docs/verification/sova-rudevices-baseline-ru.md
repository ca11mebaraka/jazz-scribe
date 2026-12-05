# Baseline: SOVA RuDevices (реальная речь, T5)

Дата: 2026-12-05 (Europe/Moscow).  
Релиз опоры: **v0.1.19** (версию не поднимали).  
Датасет: [`bond005/sova_rudevices`](https://huggingface.co/datasets/bond005/sova_rudevices).  
Манифест выборки: [`evals/corpora/sova_rudevices/manifest.json`](../../evals/corpora/sova_rudevices/manifest.json).  
Baseline JSON: [`evals/baselines/sova-rudevices-real-speech.json`](../../evals/baselines/sova-rudevices-real-speech.json).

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
| Tier | **5** (реальная разговорная RU речь, выше синтетики T0–T2) |
| Tags | `real`, `sova`, `rudevices`, `conversational`, `external` |
| Seed | `20261205` |
| N | 80 коротких реплик (1–6 с, 2–18 слов) |
| Источник | test parquet shard `data/test-00000-of-00002-…` |
| Длительность subset | **262.59 с** (~4.4 мин) |
| Пороги T5 | `max_wer=0.55`, `max_cer=0.35` (`config/evals.toml`) |
| Кеш аудио | `$JAZZ_SCRIBE_HOME/corpora/sova_rudevices/audio/` (вне репозитория) |

Команда:

```bash
pip install -e ".[evals-corpora]"
jazz-scribe evals fetch-corpus sova
jazz-scribe selftest --mode offline --corpus sova_rudevices \
  --asr faster_whisper --asr-model medium --asr-low-memory \
  --out-dir evals/runs/sova-fw-medium
```

## Baseline (CPU cloud)

| Engine | Model | WER | CER | RTF | Peak RSS | empty_hyp |
|--------|-------|----:|----:|----:|---------:|----------:|
| faster-whisper | medium | **0.326** | **0.249** | 0.66 | ~3.3 ГБ | 12/80 |
| GigaAM | v2_rnnt | **0.093** | **0.055** | 0.06 | ~2.0 ГБ | 4/80 |

Замечания:

1. Selftest-пороги профиля `balanced` (CER≤0.2) — не гейт T5; по лестнице evals subset проходит (`WER/CER` ≪ 0.55/0.35).
2. На реальной русской речи **GigaAM v2_rnnt** заметно сильнее medium Whisper (и быстрее).
3. Часть empty_hyp у Whisper — VAD/no_speech на коротких репликах, не «тишина в файле».
4. Nightly: optional step `include_sova` / schedule best-effort, `continue-on-error` (без сети job не падает).

## Дальше

1. Держать SOVA как secondary gate качества на реальной речи рядом с synthetic golden T0–T1.
2. Сверять hillclimb/polish на SOVA после изменений нормализации (не ломая synthetic golden).
3. При необходимости расширить N или добавить validation-shard при том же seed-протоколе.
4. Починить дефолтные id моделей GigaAM в профилях (`e2e_rnnt` → актуальные `v2_rnnt`/`rnnt`) — отдельно от этого корпуса.
