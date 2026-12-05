# SOVA / GigaAM candidates — 2026-12-05

Host: Linux cloud agent, **4 vCPU**, CPU-only.  
App: jazz-scribe **0.1.19→0.1.20** (polish ON unless noted).  
Corpus: `sova_rudevices` (80 clips, 262.6 s) + golden T0–T2 fixture WAV + long SOVA concat.

Raw: [`summary.json`](summary.json), [`long-summary.json`](long-summary.json), per-run folders.

## SOVA RuDevices (T5)

| Candidate | WER | CER | RTF | Peak RSS* | empty_hyp |
|-----------|----:|----:|----:|----------:|----------:|
| FW medium + polish ON | **0.352** | 0.281 | 0.73 | 3.3 ГБ | 13/80 |
| FW medium polish OFF | 0.394 | 0.333 | 0.65 | 3.9 ГБ† | 18/80 |
| FW large-v3-turbo | 0.455 | 0.374 | 0.87 | ~4 ГБ† | 20/80 |
| FW medium short prompt | 0.396 | 0.331 | 0.67 | † | — |
| FW medium beam=1 (`fast` profile) | 0.562 | 0.508 | 0.77 | † | — |
| FW medium Silero VAD | 0.431 | 0.340 | 0.67 | † | — |
| **GigaAM v2_rnnt** + polish | **0.093** | **0.055** | **0.062** | ~2.0 ГБ‡ | **4/80** |
| GigaAM polish OFF | 0.093 | 0.055 | 0.064 | † | 4/80 |
| GigaAM Silero VAD | 0.093 | 0.055 | 0.063 | † | 4/80 |

\* Peak RSS in a multi-candidate process grows; ‡ cold GigaAM ≈2 ГБ (see baseline JSON).  
† After prior Whisper loads — not cold-start.

**Polish:** на SOVA medium **не ухудшает** (WER 0.394→0.352, empty 18→13). На GigaAM нейтрален (одинаковый WER).

## Golden T0–T2 (fixture WAV, polish ON)

| Corpus | GigaAM v2_rnnt | FW medium |
|--------|---------------:|----------:|
| `smoke_ru` | **0.000** / RTF 0.05 | 0.281 / 0.44 |
| `meeting_ru` | **0.204** / 0.06 | 0.278 / 0.34 |
| `hard_terms_ru` | 1.000 (все hyp пустые) | 1.000 (все hyp пустые) |

`hard_terms` на этой VM: оба движка дают empty hyp (energy VAD / synthetic TTS) — **не сравнивать жаргон по этому прогону**; ориентир остаётся candidate JSON 2026-12-05 и polish replay 0.1.19.

## Long concat (SOVA clips → один WAV)

| Length | GigaAM WER / RTF / RSS | FW medium WER / RTF / RSS |
|--------|------------------------:|--------------------------:|
| ~64 s | **0.170** / 0.20 / **2.1 ГБ** | 0.369 / 0.26 / 4.6 ГБ |
| ~121 s | **0.148** / **0.05** / ~4.6 ГБ† | 0.578 / 0.19 / 5.6 ГБ |

GigaAM chunks >25 s портативно (fixed 20 s windows; без pyannote).

## Цена на Ryzen 7 3700X (оценка)

Cloud 4 vCPU → 3700X (8c/16t) RTF ≈ **0.55–0.70×** от таблиц выше.

| Engine | Download | Cold RSS | RTF SOVA (cloud → 3700X) |
|--------|---------:|---------:|--------------------------|
| GigaAM `v2_rnnt` | **~449 МиБ** | ~2 ГБ | 0.06 → ~0.03–0.04 |
| FW medium int8 | ~1.5 ГиБ | ~3.3 ГБ | 0.73 → ~0.4–0.5 |
| FW turbo int8 | ~1.6 ГиБ | ~5 ГБ | 0.87 → ~0.5–0.6 |

## Решение продукта (v0.1.20)

- Дефолт `live` / профили: **`asr=auto`**, язык `ru` → **GigaAM v2_rnnt** если установлен `[asr-gigaam]`, иначе Whisper.
- Не-RU / `--asr-language en` → Whisper первым (code-switch / Latin).
- Profile model ids: `v2_ctc` / `v2_rnnt` (не `e2e_*`).
- Polish остаётся ON.
