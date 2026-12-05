# SOVA ASR hillclimb — 2026-12-05 (night)

Host: Linux cloud agent, **4 vCPU**, CPU-only.  
App: jazz-scribe **0.1.21** (+ particle polish + quiet-clip gain).  
Corpus: `sova_rudevices` schema 2 — **n=160** (core 80 + stratified expansion 80), 581 s.  
Scripts: `scripts/measure_sova_asr_hillclimb.py`, `scripts/measure_sova_longform_chunks.py`, `scripts/analyze_asr_errors.py`.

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

**Do not change** default GigaAM chunking (20 s, overlap 0). 25 s + overlap regresses longform WER; stitch dedupe cannot recover.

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

## Reproduce

```bash
pip install -e ".[dev,evals-corpora,asr]"
jazz-scribe evals fetch-corpus sova
python3 scripts/measure_sova_asr_hillclimb.py
python3 scripts/measure_sova_longform_chunks.py
```

Raw: `summary.json`, per-run `candidate.json` + `error-taxonomy.json`, `longform/long-summary.json`.
