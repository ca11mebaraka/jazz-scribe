# Spike: GigaAM v2 vs v3 vs v4 (русский ASR)

Дата прогона: 2026-12-13 (Europe/Moscow).  
Ветка: `spike/gigaam-v2-v3-v4`.  
База: `main@0963edd9e0905531e253f703de9c333670699030`.  
Скрипт: `scripts/spike_gigaam_v2_v3_v4_bench.py`.  
Сырые цифры: [`gigaam-v2-v3-v4-spike-raw.json`](gigaam-v2-v3-v4-spike-raw.json).  
Design / стоимость перехода (архитектор): store `internal/task46-design-note-ru.md` (bc-776903d7).

**Продуктовый дефолт не менялся.** Версия / CHANGELOG / release-notes / теги не трогались.

## 1. Окружение

| Параметр | Portable / v2 стек | HF v3/v4 стек (отдельный `PYTHONPATH`) |
|----------|--------------------|----------------------------------------|
| Host | Linux Cloud Agent | то же |
| CPU | Intel(R) Xeon(R) Processor, **4** physical / **4** logical | то же |
| Python | 3.12.3 | 3.12.3 |
| torch | **2.5.1+cu124** | reported **2.15.0+cu132** from HF/pyannote target tree (не portable pin) |
| gigaam | PyPI **0.1.0** (`_MODEL_NAMES` = v1/v2 only) | same install present; models loaded via transformers |
| numpy | **1.26.4** | **2.5.5** (ломает `onnxruntime==1.17.3` ABI) |
| transformers | нет | **4.57.1** + `pyannote.audio==4.0.0` |
| onnxruntime | 1.17.3 (portable) | Import broken under numpy2 in this mixed tree |
| Threads | `JAZZ_ASR_CPU_THREADS` = 1 или 4 | `torch.set_num_threads` + OMP/MKL = 1 или 4 |
| Windows PowerShell 5.1 | **NOT RUN** — в среде Cloud Agent нет Windows PS 5.1 | |

Корпус: синтетические WAV из `src/jazz_scribe/selftest/fixtures/audio/` — **24** utterance  
(`smoke_ru`, `meeting_ru`, `multi_speaker_ru`, `fast_speech_ru`, `hard_terms_ru`).  
**SKIPPED (нет audio/*.wav):** `interruptions_ru`, `noise_ru` (только JSON).  
Реальные записи не использовались. Scoring: product `wer`/`cer` после `normalize_text` (`selftest/scorer.py`, `selftest/normalize.py`).

## 2. Результаты (честные цифры)

Mean WER/CER по utterance; RTF = Σ ASR wall / Σ audio; CPU-s/min = (user+sys CPU) / (audio_minutes).

| Model | Threads | Status | mean WER | mean CER | RTF | CPU·s / audio·min | peak RSS MiB |
|-------|--------:|--------|---------:|---------:|----:|------------------:|-------------:|
| `v2_ctc` | 1 | OK | 0.3864 | 0.2962 | 0.1425 | 8.50 | 1965 |
| `v2_ctc` | 4 | OK | 0.3864 | 0.2962 | 0.0445 | 9.23 | 3184 |
| `v2_rnnt` | 1 | OK | **0.3803** | 0.3497 | 0.1580 | 9.46 | 3500 |
| `v2_rnnt` | 4 | OK | **0.3803** | 0.3497 | 0.0581 | 12.29 | 3536 |
| `v3_rnnt` | 1 | OK (HF) | 0.4043 | 0.3852 | 0.1173 | 6.58 | 2167 |
| `v3_rnnt` | 4 | OK (HF) | 0.4043 | 0.3852 | 0.0460 | 9.25 | 2206 |
| `v3_e2e_rnnt` | 1 | OK (HF) | 0.4321 | 0.3333 | 0.1175 | 6.56 | 2274 |
| `v3_e2e_rnnt` | 4 | OK (HF) | 0.4321 | 0.3333 | 0.0448 | 8.96 | 2279 |
| `v4_rnnt` | 1 | OK (HF) | 0.4294 | 0.3128 | 0.0905 | 4.97 | 2318 |
| `v4_rnnt` | 4 | OK (HF) | 0.4294 | 0.3128 | 0.0370 | 7.04 | 2411 |
| `v4_ctc` | 1 | OK (HF) | 0.4047 | **0.2515** | 0.0837 | 4.56 | 2510 |
| `v4_ctc` | 4 | OK (HF) | 0.4047 | **0.2515** | **0.0332** | 6.12 | 2510 |

### BLOCKED без HF-стека (portable-only)

На чистом `gigaam==0.1.0` без `transformers`:

| Model | Status | Причина |
|-------|--------|---------|
| `v3_rnnt`, `v3_e2e_rnnt`, `v4_rnnt`, `v4_ctc` | **BLOCKED** | нет в `gigaam._MODEL_NAMES` PyPI 0.1.0; HF требует `transformers` (+ README: torch 2.8 / pyannote) |

После установки `transformers==4.57.1` + `pyannote.audio==4.0.0` в отдельный `--target` каталог прогон v3/v4 **успешен** (таблица выше). Это **не** означает готовность portable zip.

### Замечания по метрикам

- **e2e:** product `normalize_text` снимает пунктуацию → WER сопоставим с raw по словам; `v3_e2e_rnnt` всё равно хуже v2 на этом синтетическом наборе (не «штраф за запятые»). Отдельный punct-score (design §2.2) **не** считался в этом прогоне.
- **v4 dual-head:** hyp для WER взят из `raw` (если dict), ближе к synthetic refs без пунктуации.
- Синтетический TTS-корпус: абсолютные WER высокие; ранжирование **относительное**. Не переносить цифры на реальные встречи.
- Peak RSS для v2 при 4 threads вырос (особенно `v2_ctc` 1965→3184) — процесс не выгружался между прогонами; порядок прогонов: ctc→rnnt. Для жёсткого сравнения RSS нужен отдельный cold-start процесс на кандидат (ограничение spike).

## 3. Streaming / VAD (v4) — применимость к live

Официально v4: full-context + streaming 160/320/640 ms и native VAD  
(https://huggingface.co/ai-sage/GigaAM-v4, https://github.com/salute-developers/GigaAM/).  

Текущий продукт: chunked PCM + longform planner ~20 s / overlap 0.5 s / pause-snap  
(`src/jazz_scribe/asr/gigaam_engine.py`, `asr/config.py`).  

**Оценка:** streaming API v4 полезен для снижения лагов live-захвата, но требует **нового адаптера** (не drop-in в `GigaAMEngine`). В этом spike **не измерялся** streaming RTF — только batch `transcribe` на utterance WAV.

## 4. Стоимость перехода (из design note + наблюдений прогона)

Сводка из `internal/task46-design-note-ru.md` + факты этого стенда:

| Слой | Portable сейчас | v3/v4 пути |
|------|-----------------|------------|
| gigaam | `==0.1.0` (`requirements/portable-constraints.txt`) | PyPI **без** v3/v4; git 1.0.0 или HF transformers |
| torch | `==2.5.1` CPU (`package-windows.ps1`) | HF README `==2.8.0`; git optional `>=2.6` |
| numpy | force `<2` после gigaam | HF/git → **2.x** (здесь 2.5.5 ломает ORT 1.17) |
| onnxruntime | `==1.17.3` | git хочет `1.23.*` |
| transformers | нет в portable freeze | нужен `4.57.1` + `trust_remote_code=True` |
| fingerprint | `path-size-v1` | любой bump torch/ORT/numpy → новый digest / logic O4 drift |
| zip size | v2 weights ~449 MiB | v3/v4 + torch 2.8 + transformers — **не измеряли** `package-windows` на Windows |

**DLP / Windows no-admin:** `trust_remote_code=True` выполняет remote modeling code с Hub — риск для корпоративных DLP-ноутбуков; portable pin + локальный ckpt v2 безопаснее по модели угроз. Windows packaging / PS 5.1 smoke — **не прогонялись** здесь.

## 5. Рекомендация

1. **Не менять** продуктовые профили сейчас: `balanced`/`quality` → `v2_rnnt`, `fast` → `v2_ctc` (`asr/config.py:84-91`). На синтетике v2_rnnt дал **лучший mean WER**; v2_ctc близко и быстрее по RTF при 4 threads.
2. **v3/v4** на этом корпусе **не выиграли** WER; выиграли скорость (ниже RTF / CPU·s/min) и (у `v4_ctc`) CER. Имеет смысл отдельный eval на **реальном** RU speech (вне этого spike) перед любым bump portable.
3. Переход на v3/v4 = **крупный** пересмотр freeze (numpy2, torch≥2.6/2.8, ORT, возможно transformers) + engine API + fingerprint — см. design note §4–5. Не делать в том же PR, что research.
4. **v4 streaming** — отдельный spike/адаптер для live; batch-цифры этого отчёта его не закрывают.

## 6. Воспроизведение

```bash
# v2 (portable-compatible)
pip install 'gigaam==0.1.0'  # pulls torch<=2.5.1, onnxruntime==1.17.3
PYTHONPATH=src python3 scripts/spike_gigaam_v2_v3_v4_bench.py \
  --models v2_ctc v2_rnnt --out /tmp/v2.json

# v3/v4 (research only; conflicts with portable numpy/ORT)
pip install --target /tmp/gigaam_hf_deps 'transformers==4.57.1' 'pyannote.audio==4.0.0' \
  hydra-core omegaconf sentencepiece
PYTHONPATH=/tmp/gigaam_hf_deps:src python3 scripts/spike_gigaam_v2_v3_v4_bench.py \
  --models v3_rnnt v3_e2e_rnnt v4_rnnt v4_ctc --out /tmp/v34.json
```

## 7. Ограничения / блокеры

- Нет Windows PS 5.1 / `package-windows.ps1` замера размера zip.  
- Нет cold-start RSS isolation между кандидатами.  
- Нет `interruptions_ru` / `noise_ru` audio.  
- Нет реального meeting audio.  
- HF stack mixed with site-packages torch — env fingerprint для v3/v4 **не** portable-эталон.
