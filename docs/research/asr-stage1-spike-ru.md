# ASR Stage 1 Technical Spike — GigaAM v4 official ONNX + INT8 + Silero

Дата прогона: **2026-12-14** (Europe/Moscow).  
Issue: [#251](https://github.com/ca11mebaraka/jazz-scribe/issues/251).  
Скрипт: [`scripts/spike_asr_stage1_bench.py`](../../scripts/spike_asr_stage1_bench.py).  
Windows launcher: `scripts/run-asr-stage1-spike.ps1` / `.cmd`.  
Сырые цифры: [`asr-stage1-spike-raw.json`](asr-stage1-spike-raw.json)  
(`schema`: `jazz-scribe.asr-stage1-spike.v1`).

**Продуктовый дефолт не менялся** (GigaAM v2). Миграция не начиналась.  
Разбор причин провала гейта ΔWER и правки `docs/design/*` — у архитектора каналов релизов (отдельная ветка); этот PR отдаёт только измерения + скрипт.

## 1. Четыре пункта задания

| # | Пункт | Статус | Итог |
|---|--------|--------|------|
| 1 | Официальный `to_onnx` | **OK** (FP32) | `v4_rnnt` → encoder (~953 MB) + advance (~12.8 MB) + yaml + tokenizers |
| 1b | Официальный INT8 | **SKIPPED** | В `salute-developers/GigaAM` нет INT8/QDQ рецепта; `to_onnx` — FP32 (float16 только для CUDA encoder) |
| 1c | Experimental ORT INT8 от официального encoder | **OK (UNTRUSTED)** | `quantize_dynamic` QUInt8 → ~240 MB; для ΔWER research only |
| 2 | Воспроизводимый Windows-скрипт | **OK** | relative paths; cold RSS в subprocess; PS1/CMD launcher |
| 3 | Silero crosstalk на синтетике | **OK** | 8 кейсов (overlap+noise overlays из fixture WAV); lexical cut proxy |
| 4 | Гейт ΔWER ≤ 0.5 п.п. | **FAIL** (цифры ниже) | Анализ root-cause — архитектор; сырьё в raw JSON |

## 2. Окружение (Cloud Agent Linux)

| Параметр | Значение |
|----------|----------|
| Host | Linux Cloud Agent, Xeon, 4 logical |
| Python | 3.12.3 |
| Official stack | `PYTHONPATH=<git GigaAM>:src` — salute-developers/GigaAM tip |
| Product C0 | PyPI `gigaam` (изолирован от git clone в C0 / iso-prod) |
| onnxruntime | 1.32.0 |
| onnx_asr | 0.13.0 |
| Windows PS 5.1 / NFR owner laptop | **NOT RUN** |

Корпус: **24** synthetic WAV (`smoke_ru`, `meeting_ru`, `multi_speaker_ru`, `fast_speech_ru`, `hard_terms_ru`).  
**SKIPPED (нет audio/*.wav):** `interruptions_ru`, `noise_ru` — для VAD вместо них сгенерированы synthetic overlays в `.cache/asr_stage1/synth_overlays/` (gitignored).  
Scoring: product `normalize_text` + `wer`/`cer`. Реальные записи не использовались.

## 3. Официальный экспорт

```text
.cache/asr_stage1/official_fp32/   # gitignored; пересобрать --export
  v4_rnnt_encoder.onnx      ~953 MB  FP32
  v4_rnnt_advance.onnx      ~12.8 MB
  v4_rnnt.yaml
  v4_rnnt_*_tokenizer.model
```

SHA256 и sizes — в raw JSON → `official_export`.  
Экспорт: `gigaam.load_model("v4_rnnt", fp16_encoder=False).to_onnx(dir, dtype=float32)`.

**Official INT8 recipe:** `official_int8_recipe.status = SKIPPED` с точной причиной в JSON.

**Experimental derived INT8:** `experimental_int8` — ORT dynamic на encoder; advance/tokenizers скопированы FP32; `trust: UNTRUSTED`.

## 4. Метрики (intra_op=4, in-process WER; RSS — из isolated)

| Config | mean WER | mean CER | RTF | cold_start_s (iso) | peak RSS MiB (iso) |
|--------|---------:|---------:|----:|-------------------:|-------------------:|
| C0 prod `v2_rnnt` torch | **0.380** | 0.350 | 0.058 | 2.59 | **1937** |
| C1 official FP32 ORT | 0.459 | 0.341 | 0.095 | 2.00 | **1892** |
| C1b community FP32 | 0.459 | 0.341 | 0.043 | 1.87 | **1321** |
| C2a community INT8 | 0.529 | 0.349 | 0.040 | 0.83 | **495** |
| C2b experimental official INT8 | 0.483 | 0.367 | 0.093 | 1.01 | **913** |
| C3 community INT8 + Silero | 0.409 | 0.297 | 0.060 | 0.92 | **505** |
| C4 community CTC INT8 | 0.408 | 0.255 | 0.035 | — | — |

Полная матрица intra 2/4/8 — в raw JSON `runs[]`.  
In-process `peak_rss_mb` в матрице **не** использовать для гейта (накопительный); только `isolated_rss[]`.

## 5. Гейты ΔWER (INT8 − FP32), порог ≤ 0.5 п.п.

| Пара | ΔWER п.п. | Статус |
|------|----------:|--------|
| community INT8 − official FP32 | **+6.945** | **FAIL** (как task47) |
| community INT8 − community FP32 | **+6.945** | **FAIL** |
| experimental ORT INT8 − official FP32 | **+2.414** | **FAIL** (лучше community, гейт всё равно не берёт) |

Community FP32 WER **совпал** с official FP32 (0.459265) на этом корпусе — удобная опора для анализа квантования.

## 6. Silero crosstalk (синтетика)

Метод: смешение пар fixture WAV с overlap + white-noise; сравнение hyp full-file vs `with_vad(silero)`; lexical proxy = токены, пропавшие относительно full hyp / ref.

| Summary | Значение |
|---------|----------|
| cases_ok | 8 |
| mean_dropped_vs_full | 0.375 слова/кейс |
| mean_ref_missing_vad_only | **0.0** |
| mean_vad_trim_fraction | 0.098 |
| vad_empty | 0 |

Интерпретация: на синтетических overlays грубых «обрезанных ref-слов только из‑за VAD» не видно; небольшие drops vs full hyp есть на отдельных overlap+noise кейсах (детали в JSON `silero_crosstalk.measurement.cases`).

## 7. Что нужно владельцу на Windows

1. Windows 10/11 x64, ~16 GB RAM, без admin.  
2. Python 3.11+ venv; `pip install torch` (CPU), `onnxruntime`, `onnx_asr`, `soundfile`, `omegaconf`, `hydra-core`, `sentencepiece`, `tqdm`; желательно `numpy<2` для portable ABI.  
3. `git clone https://github.com/salute-developers/GigaAM`.  
4. Из корня jazz-scribe: `pip install -e ".[asr-gigaam]"` (для C0).  
5. Сеть один раз: HF (community INT8 / Silero) + чекпоинты GigaAM.  
6. Запуск:

```powershell
.\scripts\run-asr-stage1-spike.ps1 -GigaamSrc C:\src\GigaAM
```

Результат: `docs/research/asr-stage1-spike-raw.json` (перезапись).  
Дистрибутив / 8h soak / packaging size — **NOT RUN** здесь.

## 8. Handoff архитектору

| Артефакт | Путь |
|----------|------|
| Raw JSON (repo) | `docs/research/asr-stage1-spike-raw.json` |
| Store copy | coordinator store `internal/task251-spike/asr-stage1-spike-raw.json` |
| Schema | `jazz-scribe.asr-stage1-spike.v1` |
| Ключевые поля | `official_export`, `official_int8_recipe`, `experimental_int8`, `runs`, `isolated_rss`, `gates`, `silero_crosstalk` |

`docs/design/ASR_BENCHMARK_PLAN.md` / roadmap **не** правились в этом PR.
