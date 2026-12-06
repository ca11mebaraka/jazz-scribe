# SOVA ASR hillclimb — 2026-12-05 (night)

Host: Linux cloud agent, **4 vCPU**, CPU-only.  
App: jazz-scribe **0.1.21** (+ particle polish + quiet-clip gain).  
Corpus: `sova_rudevices` schema 2 — **n=160** (core 80 + stratified expansion 80), 581 s.  
Scripts: `scripts/measure_sova_asr_hillclimb.py`, `scripts/measure_sova_longform_chunks.py`, `scripts/measure_sova_robustness.py`, `scripts/analyze_asr_errors.py`.

## SOVA T5 (160 clips)

| Candidate | WER | CER | RTF | empty | Verdict |
|-----------|----:|----:|----:|------:|---------|
| **GigaAM + kto/почему particle polish** | **0.052** | **0.024** | **0.075** | 2/160 | **promote** (кому-/почему-то) |
| GigaAM v2_rnnt + quiet-clip gain before VAD | 0.055 | 0.024 | 0.069 | 2/160 | prior promote |
| GigaAM v2_rnnt + declined particle polish | 0.079 | 0.052 | 0.067 | 7/160 | prior promote |
| GigaAM v2_rnnt + base particle polish | 0.086 | 0.056 | 0.058 | 8/160 | prior promote |
| GigaAM v2_rnnt (pre-particle) | 0.097 | 0.058 | 0.057 | 8/160 | baseline before polish |
| GigaAM v2_ctc | 0.131 | 0.065 | 0.046 | 9/160 | slower quality; faster RTF |
| GigaAM silero VAD | 0.097→same | — | 0.058 | 8 | no gain vs energy |
| GigaAM polish OFF | 0.097 | 0.058 | 0.058 | 8 | neutral on short clips (pre-particle) |
| chunk 25 s / overlap 2–5 s | 0.097 | — | — | 8 | **no effect on short clips** |
| FW medium beam=3 (default) | 0.298 | 0.216 | 0.519 | 19 | fallback only |
| FW medium beam=1 | 0.325 | 0.245 | 0.520 | 21 | worse |
| FW medium beam=5 | 0.331 | 0.246 | 0.513 | 24 | worse |
| FW medium temp=0.2 | 0.312 | 0.237 | 0.544 | 23 | worse |
| FW medium Silero | 0.320 | 0.251 | 0.553 | 24 | worse |

Strata mean WER (GigaAM + kto/почему particles): overall **0.052** (quiet-clip 0.055 → polish-only 0.052).

### Error taxonomy (latest promote)

Classes on non-zero WER: `empty_hyp` 2 · `numbers` 7 · `other` ~34 · `joins` 1.  
Quiet-clip soft preamp (`boost_quiet_pcm16` before VAD): **0.079→0.055**, empty 7→2.  
Particle follow-up: `кому-/кто-/что-нибудь`, `почему-/куда-/когда-то` (**0.055→0.052** polish-only, 2↑/0↓ on hyps; golden smoke 0.0 / meeting 0.204). Discourse «на то» / «то есть» not glued.  
Remaining empties: scorer misalignment on hard substitutions (`00454`, `01149`), not silence.

## Longform concat (chunk lever — real signal)

| Length | chunk20/ov0 | chunk25/ov2 | chunk25/ov5 | v2_ctc chunk20 |
|--------|------------:|------------:|------------:|---------------:|
| ~60 s WER | **0.170** | 0.206 | 0.333 | 0.220 |
| ~120 s WER | **0.141** | 0.156 | 0.350 | 0.175 |

**Longform defaults (updated 2026-12-06):** 20 s chunks, **0.5 s** overlap, **±1 s** pause-snap ([ADR-0015](../../adr/0015-gigaam-pause-snap-longform.md), [`pause-snap/`](pause-snap/)). Do **not** revert to large fixed overlap (2–5 s) or 25 s windows — those still regress.

## Channel robustness (2026-12-06 night)

Dev n=80 / sealed n=80. Full table: [`robustness/README.md`](robustness/README.md).

| Condition (dev) | WER | CER | vs clean |
|-----------------|----:|----:|---------:|
| clean | 0.072 | 0.034 | — |
| white SNR10 / pink SNR10 | 0.117 / 0.112 | 0.051 / 0.057 | +4–5 pp |
| reverb RT0.7 (worst) | **0.134** | 0.076 | **+6.1 pp** |
| telephony 8 kHz | 0.080 | 0.037 | +0.8 pp |
| Opus 24 / 16 kbps | 0.068 / 0.074 | 0.033 / 0.036 | ~flat\* |

\*Opus path applies `peak_normalize` — not a claim that compression helps.

Cheap levers (AGC, HP80, pre-emphasis 0.97, VAD 0.006/0.015): **none** cleared sealed ≥0.5 pp with 0 clean regression. Best DEV: pre-emphasis on reverb −0.46 pp but clean +0.31 pp; sealed −0.30 pp — **no product change**.

Long ≥20 min (looped SOVA, 1202 s, pre-pause-snap): long WER 0.107 vs per-clip 0.072 (Δ +3.5 pp); boundary low-hit 2/80; RSS +716 MB on long decode, flat across loops — **no leak**. Later same day: pause-snap promote — see [`pause-snap/`](pause-snap/).

### Long-gap root cause (300 s re-measure)

Full write-up: [`long-gap/README.md`](long-gap/README.md).

| Lever on ~300 s concat | WER | vs default 20/0 |
|------------------------|----:|----------------:|
| per-clip hyps joined | 0.067 | −3.7 pp (oracle stitch) |
| **chunk 20 / ov 0 (default)** | **0.104** | — |
| chunk 15 / ov 1 | 0.117 | +1.3 pp |
| chunk 20 / ov 2 | 0.144 | +4.0 pp |
| chunk 30 / ov 0 (clamped ≤25 s) | 0.119 | +1.5 pp |
| Energy-VAD spans → ASR | 0.563 | +46 pp |

Edits on default long hyp: sub 36 / ins 17 / del 9; **43.5%** of errors within ±0.75 s of clip pauses (ins enriched near joints). **No ≥0.5 pp promote** vs 20/0. Engine now clamps chunk windows to ≤25 s so `chunk_s=30` no longer crashes GigaAM.

## Golden T0–T2 (GigaAM v2_rnnt)

| Corpus | WER | Note |
|--------|----:|------|
| smoke_ru | **0.000** | ok |
| meeting_ru | **0.204** | ok / unchanged vs prior |
| hard_terms_ru | 1.000 | empty_hyp on synthetic TTS — not a RU-default gate |

## GigaAM v3 / punctuation

- Package `gigaam==0.1.0` models: `v1_*`, `v2_ctc|rnnt|ssl`, aliases — **no v3**.
- CDN `cdn.chatwm.opensmodel.sberdevices.ru/GigaAM` — no punct-restore model exposed in this package.
- **Recommendation:** stay on `v2_rnnt`; revisit v3 when upstream publishes ids + CPU pack size.

## Recommendations (defaults)

| Lever | Change default? | Why |
|-------|:---------------:|-----|
| Quiet-clip soft gain before VAD | **yes** (shipped) | SOVA 0.079→0.055 WER, empty 7→2, golden OK |
| Particle kto/почему/-нибудь forms | **yes** (shipped) | SOVA 0.055→0.052 polish-only, golden OK |
| Particle hyphen polish (incl. declined) | **yes** (shipped) | SOVA 0.097→0.079 WER, golden OK |
| Teen/тысяч number maps | **yes** (shipped, safe set) | display + scorer canonicalize; skipped ambiguous «двадцать три» |
| GigaAM chunk 25 s / overlap | **no** | longform regression |
| Silero outer VAD | **no** | neutral/worse |
| v2_ctc as balanced | **no** | +4 pp WER vs rnnt |
| Whisper beam/temp | **no** | all worse than beam=3 temp=0 |
| GigaAM v3 | **n/a** | unavailable in 0.1.0 |
| AGC / HP80 / pre-emphasis / VAD RMS tweak | **no** | sealed <0.5 pp or clean regress (see `robustness/`) |

## Reproduce

```bash
pip install -e ".[dev,evals-corpora,asr]"
jazz-scribe evals fetch-corpus sova
python3 scripts/measure_sova_asr_hillclimb.py
python3 scripts/measure_sova_longform_chunks.py
python3 scripts/measure_sova_robustness.py --n-dev 80 --n-sealed 80 --engines gigaam
```

Raw: `summary.json`, per-run `candidate.json` + `error-taxonomy.json`, `longform/long-summary.json`, `robustness/`.
