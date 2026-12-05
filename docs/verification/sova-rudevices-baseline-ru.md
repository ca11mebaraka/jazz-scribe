# Baseline: SOVA RuDevices (реальная речь, T5)

Дата: 2026-12-05 (Europe/Moscow).  
Релиз опоры: **v0.1.21** (+ particle polish).  
Датасет: [`bond005/sova_rudevices`](https://huggingface.co/datasets/bond005/sova_rudevices).  
Манифест выборки: [`evals/corpora/sova_rudevices/manifest.json`](../../evals/corpora/sova_rudevices/manifest.json) (schema **2**, n=160).  
Baseline JSON: [`evals/baselines/sova-rudevices-real-speech.json`](../../evals/baselines/sova-rudevices-real-speech.json).  
Hillclimb: [`sova-asr-hillclimb-2026-12-05/`](sova-asr-hillclimb-2026-12-05/).

## Карточка датасета

| Поле | Значение |
|------|----------|
| Лицензия | **CC BY 4.0** (атрибуция SOVA.ai / Zubarev, Moskalets) |
| Объём (полный) | ~100 ч / 85 750 примеров / ~10.7 ГБ на Hub |
| Сплиты HF | train / validation / test |
| Формат | Parquet; поля `audio` + `transcription` |
| Ограничения | Не идентифицировать дикторов |
| В git | только манифест (id+sha256+теги); аудио вне git |

## Наша выборка (schema 2)

| Параметр | Значение |
|----------|----------|
| Alias / id | `sova` → `sova_rudevices` |
| Tier | **5** |
| Seed | `20261205` |
| N | **160** (core **80** = v1 ids + expansion **80**) |
| Strata | `numbers` / `fast` / `noisy` / `long` (квоты по 20) |
| Дикторы | speaker id нет → diversity через spread `row_index` |
| Длительность | **581.0 с** (~9.7 мин) |
| Пороги T5 | `max_wer=0.55`, `max_cer=0.35` |
| Кеш аудио | `$JAZZ_SCRIBE_HOME/corpora/sova_rudevices/audio/` |

```bash
pip install -e ".[evals-corpora,asr-whisper,asr-gigaam]"
jazz-scribe evals fetch-corpus sova
jazz-scribe selftest --mode offline --corpus sova_rudevices \
  --asr gigaam --asr-model v2_rnnt --out-dir evals/runs/sova-gigaam
```

## Baseline (CPU cloud, 0.1.21 + particle polish)

| Engine | Model | Polish | WER | CER | RTF | Peak RSS | empty_hyp |
|--------|-------|:------:|----:|----:|----:|---------:|----------:|
| **GigaAM** | **v2_rnnt** | ON+particles | **0.086** | **0.056** | **0.058** | ~2.1 ГБ | **8/160** |
| GigaAM | v2_rnnt | ON (pre-particle) | 0.097 | 0.058 | 0.057 | ~2.1 ГБ | 8/160 |
| GigaAM | v2_ctc | ON | 0.131 | 0.065 | 0.046 | — | 9/160 |
| faster-whisper | medium | ON | 0.298 | 0.216 | 0.519 | ~2.3 ГБ | 19/160 |

Замечания:

1. Particle polish на SOVA **улучшает** GigaAM (~−0.01 WER) без регрессии golden smoke/meeting.
2. Chunk 25 s + overlap на longform **хуже** 20 s/0 — дефолт чанкинга не менять.
3. Whisper beam≠3 и temp>0 на SOVA **хуже**.
4. GigaAM **v3** в `gigaam==0.1.0` **нет**; punct-модели нет.
5. Nightly: optional `include_sova`, `continue-on-error`.

## Дальше

1. Снижать `empty_hyp` (outer VAD / min_speech) без роста WER.
2. Реальные IT-meeting WAV для jargon/EN.
3. Live chunk join — отдельно от offline SOVA.
