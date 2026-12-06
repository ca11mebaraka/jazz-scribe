# ASR quality night — 2026-12-07 (RU live readiness)

Дата прогона: **2026-12-07** (Europe/Moscow, ночь с 2026-12-06 → утро 2026-12-07).  
Репозиторий: `ca11mebaraka/jazz-scribe`, tip `main` после кругов 1–4 (`a9a476f`+).  
Область: **локальный ASR** (GigaAM primary) + постобработка / VAD / selftest scoring.  
Не трогали: теги, релизы; PR **#118** / **#119** не в scope.  
Глоссарные паки: **opt-in** (решение заказчика; default packs не flip).  
Облачные API: не использовались.

Privacy: только синтетика / публичный SOVA RuDevices hyp snapshot; секреты не печатались.

## 1. Что меряли

| Набор | Источник | n | Заметка |
|-------|----------|--:|--------|
| SOVA RuDevices | `sova-gigaam-particle-kto-pochemu` | 160 | decode snapshot + quiet-clip + particle polish |
| SOVA splits | `robustness/splits.json` | **dev 80 / sealed 80** | pin WER **0.052**, tol +0.015 |
| Golden smoke_ru | `golden-smoke_ru-particle-kto-pochemu` | 5 | fixture WAV |
| Golden meeting_ru | `golden-meeting_ru-particle-kto-pochemu` | 7 | fixture WAV; phonetic product terms |
| meeting_ru expanded | fixtures (+#148) | **14** | coverage: dates/names/anglicisms/interrupt/shorts |
| Jargon phrases | `evals/glossary/asr-term-phrases.jsonl` | 70 (78 term tokens) | ASR-like hyp replay |
| Neutral FP | `config/glossaries/eval/neutral-ru.txt` | 297 | DEFAULT glossary-only |
| Noise / distant | `robustness/curves.json` + gain=0.15 slice | 80 / 20 | channel + far-mic proxy |
| Stitch synthetic | punct-broken overlap | — | longform join |
| Silence dumps | postprocess unit | — | caption hallucinations |
| VAD device / short | unit | — | rate flush, short pause, flush force |

## 2. Baseline (до ночных фиксов)

| Метрика | Значение |
|---------|---------:|
| SOVA all WER / CER | **0.05295** / 0.02357 |
| SOVA sealed WER | **0.03428** |
| SOVA dev WER | 0.07220 |
| SOVA empty_hyp (scorer) | 2/160 |
| Attribution accuracy | 0.9875 |
| Speaker confusion | **0** |
| smoke_ru WER | **0.000** |
| meeting_ru WER (stored hyp) | **0.204** |
| Jargon term-acc default / packs | 9.0% / **100%** (packs opt-in) |
| Multi-speaker attribution | 1.0 (offline perfect path) |

## 3. Фиксы по кругам (squash-merge, CI зелёный)

### Круг 1 — phonetic / stitch / silence

| PR | Рычаг | До → После | Sealed |
|----|-------|------------|--------|
| [#121](https://github.com/ca11mebaraka/jazz-scribe/pull/121) | DEFAULT phonetic dumps (`салютжас`, `джигаэм`, …) | meeting **0.204 → 0.037** | Δ **0** |
| [#132](https://github.com/ca11mebaraka/jazz-scribe/pull/132) | Punct-aware longform stitch | punct-overlap **0.57 → 0.00** | N/A |
| [#137](https://github.com/ca11mebaraka/jazz-scribe/pull/137) | Silence `like and subscribe` / `Music` | dumps dropped | N/A |

### Круг 2 — empty_hyp / meeting expand / device+pause

| PR | Рычаг | До → После | Sealed |
|----|-------|------------|--------|
| [#147](https://github.com/ca11mebaraka/jazz-scribe/pull/147) | Positional scorer align (false empty_hyp) | empty **2→0** (recovered hyps); all WER 0.05295→0.05371 | **0.03428** flat |
| [#148](https://github.com/ca11mebaraka/jazz-scribe/pull/148) | Expand `meeting_ru` (+7 utt) | coverage only | N/A |
| [#149](https://github.com/ca11mebaraka/jazz-scribe/pull/149) | VAD device-rate / short-pause tests (#144 already shipped flush) | contract locked | N/A |
| [#157](https://github.com/ca11mebaraka/jazz-scribe/pull/157) | IT letter-spell / phonetics in DEFAULT | jargon **9%→29.5%** | Δ **0** |
| [#161](https://github.com/ca11mebaraka/jazz-scribe/pull/161) | VAD `flush(force=True)` short backchannels | 0.35s «Ок» kept at meeting end | N/A |

### Круг 3 — FP guard / distant / fillers

| PR | Рычаг | До → После | Sealed |
|----|-------|------------|--------|
| [#167](https://github.com/ca11mebaraka/jazz-scribe/pull/167) | Drop bare `джира`/`онколл` from DEFAULT + FP test | jargon **29.5%→25.6%**; neutral FP traps **0** | Δ **0** |
| [#169](https://github.com/ca11mebaraka/jazz-scribe/pull/169) | Quiet thr **0.01→0.02**; keep `хм`/`эм`/`ээ` | distant gain=0.15 n=20 mean WER **−0.36 pp** | clean newly-boosted Δ **0** |

Не promote:

- Flip expanded jargon packs → default (заказчик: opt-in).
- `профиль баланса`→`balanced` (everyday RU FP).
- Bare «двадцать три»→23; channel noise levers (white/pink/reverb) — prior night, no sealed gate.
- Bare brand tokens `джира`/`онколл` in DEFAULT (снято #167).

## 4. Итоговая таблица до / после (круг 4 — tip main)

Перезамер **2026-12-07 ~02:15 Europe/Moscow** на tip `main` (`a9a476f`).

| Метрика | Baseline (до ночи) | После кругов 1–3 | Круг 4 remeasure | vs baseline |
|---------|-------------------:|-----------------:|-----------------:|:-----------:|
| SOVA all WER (particle report) | **0.05295** | 0.05295 | **0.05295** | pin ok |
| SOVA all WER (recovered empty hyps) | — | 0.05371 | **0.05371** | +0.0008 |
| SOVA sealed WER | **0.03428** | 0.03428 | **0.03428** | **0** |
| SOVA empty_hyp (false scorer) | 2/160 | 0 (positional) | **0** recovered | fixed |
| smoke_ru WER | **0.000** | 0.000 | **0.000** | **0** |
| meeting_ru WER (re-polish n=7) | **0.204** | 0.037 | **0.037** | **−0.167** |
| Jargon default term-acc | 9.0% | 25.6% (#167) | **25.6%** (20/78) | **+16.6 pp** |
| Jargon packs term-acc | 100% opt-in | 100% opt-in | **100% opt-in** | packs opt-in |
| Stitch punct-overlap WER | 0.57 | 0.00 | **0.00** | fixed |
| Silence EN dumps | unfiltered | filtered | **filtered** | ok |
| Quiet RMS thr | 0.01 | 0.02 | **0.02** | distant |
| Speaker confusion (SOVA) | **0** | 0 | **0** | **0** |
| Noise worst (reverb RT0.7, saved) | +6.1 pp vs clean | no lever | **no promote** | residual |

Watch pin: `WER 0.0529 ok vs pin 0.0520 (Δ +0.0009)`.

### Круг 4 — регрессионный вердикт

Против цифр первого отчёта (**SOVA 0.053**, **sealed 0.034**, **meeting 0.037**):

- SOVA all **0.05295** — держит pin (≤ 0.052+0.015).
- Sealed **0.03428** — без регрессии.
- meeting re-polish **0.037** — без регрессии.
- **Откатов / hotfix PR не потребовалось.**

## 5. Риски к утру (живые конференции)

1. **IT jargon без opt-in пака** — default term-acc ~26% (letter-spell/phonetics); полный pack 100% только с `--asr-glossary-file` / project glossary.
2. **Шум / реверб** — white/pink SNR10 и reverb RT0.7 всё ещё +4…+6 pp на DEV; cheap levers не прошли sealed gate.
3. **Смешанный dual-join PCM** — продукт на per-participant PCM; offline interruptions attribution ок, живой dual-join этой ночью не прогонялся.
4. **FW turbo short-chunk** — fallback может резать sub-second; primary GigaAM + VAD flush(#161) закрывают meeting-end «Ок»/«Угу».
5. **Пунктуация протокола** — ASR без punct-модели; extractive на словах/числах.
6. **«баланса» vs balanced** — сознательно не мапится (FP).

## 6. Reproduce

```bash
# SOVA watch pin
PYTHONPATH=src python3 scripts/check_sova_wer_watch.py \
  --report docs/verification/sova-asr-hillclimb-2026-12-05/sova-gigaam-particle-kto-pochemu/selftest-report.json

# Jargon (packs opt-in, skip TTS)
PYTHONPATH=src python3 scripts/measure_glossary_asr_terms.py --skip-tts

# Unit gates
PYTHONPATH=src python3 -m pytest \
  tests/test_asr_polish.py tests/test_gigaam_defaults.py \
  tests/test_postprocess_edges.py tests/test_vad_utterance_segmenter.py \
  tests/test_selftest_scorer.py tests/test_selftest_resilience_corpora.py -q
```

## 7. Вердикт

Готовность RU-ASR к лайву: **SOVA pin держится (0.053 ≤ 0.052+0.015)**, sealed **0.034** без регрессии, smoke **0**, meeting phonetic **0.037**, empty_hyp scorer false-positive снят, distant quiet thr поднят, DEFAULT IT-phonetics с FP-guard, packs **opt-in**. Главный операционный риск утра — **не включённый jargon pack** на IT-встречах и channel noise/reverb без нового lever.
