# RU ASR CPU benchmark (no-admin portable)

Дата: 2026-12-05  
Issue: #22  
Среда: Linux VM (4 vCPU, 16 GB RAM), CPU only, без admin-прав.

## Scope

Сравнение на русском synthetic-наборе (espeak-ng, 6 фраз) для:

- faster-whisper `small`/`medium`/`large-v3-turbo` (`compute_type=int8`)
- GigaAM-v3 через `onnx-asr` (`gigaam-v3-e2e-rnnt`, int8), если запускается портативно

Метрики:

- WER (по эталонным фразам synthetic-набора)
- RTF (`infer_seconds / audio_seconds`)
- peak RSS (приближенно, `ru_maxrss`)

Сырые данные: [`ru-asr-cpu-benchmark-2026-12-05/results.json`](ru-asr-cpu-benchmark-2026-12-05/results.json)

## Results

| Engine | Model | WER | RTF | Peak RSS MB | Notes |
|---|---|---:|---:|---:|---|
| faster-whisper | small (int8) | 0.8437 | 0.0032 | 1459.4 | Самая низкая память |
| faster-whisper | medium (int8) | 0.7857 | 0.0030 | 4454.8 | Лучше small по WER |
| faster-whisper | large-v3-turbo (int8) | **0.5786** | 0.0033 | 5052.6 | Лучшая WER, но чаще галлюцинации/мусор |
| onnx-asr | gigaam-v3-e2e-rnnt (int8) | 0.7667 | 0.0466 | 5052.6* | Портативно запускается, но медленнее FW на этом synthetic |

\* RSS для GigaAM измерен в том же процессе после FW; трактовать как верхнюю оценку.

## Observations

1. `large-v3-turbo` дал лучшую WER на synthetic, но показал повторяемые шумовые вставки/галлюцинации на коротких кусках.
2. `medium` — более стабильный компромисс (WER лучше `small`, меньше артефактов, чем `large-v3-turbo`).
3. GigaAM-v3 через `onnx-asr` запускается портативно без админ-прав (требование выполнено), но на этом датасете уступил по RTF и качеству турбо-модели.
4. Набор synthetic искажает абсолютные цифры; результаты использовать как относительный сигнал для профилей, не как финальный продуктовый WER.

## Profile decision (default)

- **fast:** faster-whisper `small` int8, `beam=1`
- **quality:** faster-whisper `medium` int8, `beam=3`
- **balanced:** faster-whisper `medium` int8

Почему не `large-v3-turbo` в default quality:

- заметные галлюцинации на коротких сегментах;
- +~0.6 GB peak RSS относительно medium в этом прогоне;
- для CPU/no-admin baseline важнее стабильность и предсказуемость.

## Decode / anti-hallucination settings

В коде закреплены:

- `language="ru"`
- `vad_filter=True`
- `initial_prompt` (RU meeting context + glossary terms)
- `beam_size`: fast=1, quality=3
- `condition_on_previous_text=False`
- `no_speech_threshold` и `compression_ratio_threshold`
- пост-фильтр blocklist (`Продолжение следует`, `Субтитры создавал`, `Thanks for watching`) и эвристика «слишком длинный текст на короткий сегмент».

## Next verification

1. Повторить benchmark на Windows 10/11 no-admin (целевая платформа).
2. Добавить открытые реальные RU-семплы (не synthetic) для более валидного WER.
3. Live check на 2+ спикерах с очередью сегментов и RTF под нагрузкой.
