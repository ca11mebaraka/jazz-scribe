# Spike 2. ASR on CPU for jazz-scribe (Russian-first)

> **Устарело как продуктовый контракт.** Актуальные defaults: [ADR-0007](../adr/0007-gigaam-ru-auto.md) (RU GigaAM `v2_*`, Whisper `balanced→medium`, VAD `energy`). ADR-0002 superseded. Ниже — исторический spike + synthetic turbo bench; SOVA real-speech см. `docs/verification/sova-*`.

Date: 2026-12-04.  
Scope: local CPU transcription for per-participant PCM streams from SaluteJazz (no diarization). Compare engines/models for WER, RTF, memory; define fast/quality profiles; sketch VAD, incremental write, and silence-hallucination mitigations.  
Related ADR: [docs/adr/0002-asr-on-cpu.md](../adr/0002-asr-on-cpu.md) (historical) → [0007](../adr/0007-gigaam-ru-auto.md).

## 2026-12-05 update (synthetic RU benchmark)

New benchmark artifact: [`docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md`](../verification/ru-asr-cpu-benchmark-report-2026-12-05.md) with raw data in `docs/verification/ru-asr-cpu-benchmark-2026-12-05/results.json`.

Quick summary (Linux CPU, synthetic RU TTS set):

- faster-whisper `small` int8: WER 0.8437, peak RSS ~1459 MB
- faster-whisper `medium` int8: WER 0.7857, peak RSS ~4455 MB
- faster-whisper `large-v3-turbo` int8: WER 0.5786, peak RSS ~5053 MB (but noisier short-chunk outputs)
- GigaAM-v3 (`onnx-asr`, int8): WER 0.7667, RTF 0.0466 (portable run confirmed)

**Customer decision (2026-12-05):** product profiles in code are now `fast=small`, `balanced/quality=large-v3-turbo` (int8), with turbo-specific anti-hallucination controls and RAM auto-fallback (`--asr-low-memory` / free-RAM probe → medium/small). GigaAM stays optional via `auto` when installed.

Disk/RAM estimates for portable ops: small ≈0.5 GB disk / ~1.6 GB RAM; turbo ≈1.7 GB disk / ~5.2 GB RAM. Slim win-x64 zip still excludes weights.

## 1. Verdict (proposed → customer-tuned)

**Product default (FW path):** **faster-whisper `large-v3-turbo` int8 + VAD + turbo short-chunk filters**.  
**Fast path:** **faster-whisper `small` int8**.  
**Optional plugin:** GigaAM-v3 when the ONNX extra is installed.

| Profile | Model | Why |
|---|---|---|
| **default / balanced / quality** | faster-whisper `large-v3-turbo` int8 | Best synthetic RU WER in project bench (0.58 vs medium 0.79 / small 0.84); customer-selected primary |
| **fast** | faster-whisper `small` int8, `beam_size=1` | ~1.5 GB RSS and better N-speaker headroom; turbo stays off this profile on purpose |
| **RAM fallback** | `medium` then `small` int8 | When free RAM < ~5 GB or operator passes `--asr-low-memory` |
| **optional RU plugin** | GigaAM-v3 `e2e_rnnt` (ONNX) | Still strong publicly; packaging/optional install path |
| **constrained / smoke** | Vosk `small-ru-0.22` | Tiny download (~45 MB), very fast; **not** a product quality default |

**Status remains `proposed` for Windows/live WER**, but profile mapping above is **accepted by customer** for the portable CPU product path.  
Markers still open: **pending Windows CPU measurement**, **pending real meeting audio** (multi-speaker, WebRTC Opus/PCM, office laptop).

Turbo needs ~5 GB RAM and careful short-chunk filtering; keep `fast=small` when many tracks overlap or laptops are memory-tight.

## 2. Product constraints that drive the choice

- Windows 10/11, **no admin**, portable folder; CPU-only by default (no GPU required).
- **Per-participant tracks** already separated → diarization out of scope.
- Incremental transcription: VAD and/or fixed windows (~10–30 s); append segments to disk so a crash does not lose prior text.
- Russian primary; mixed speech (англицизмы, product names) must not collapse.
- Concurrent speakers **N**: processing must stay near real time (product acceptance: lag ≤ ~2 min after speech; ideally RTF ≪ 1/N per worker pool).
- Models downloaded into local app dir (not git).

## 3. Candidates

| Engine | Runtime | Russian fitness | Streaming / segment | Packaging notes |
|---|---|---|---|---|
| **GigaAM v3** | ONNX Runtime / official PyTorch; `onnx-asr` wrappers | Purpose-built RU; strong on noisy / conversational sets | Batch on VAD chunks (true frame-streaming variants exist but less mature) | MIT (upstream GigaAM); ONNX wheels OK for portable Python |
| **faster-whisper** | CTranslate2 int8/float32 | Multilingual Whisper; good RU, weaker than GigaAM on noisy RU | Segmented batch + optional `vad_filter` (Silero) | Excellent Python UX; CTranslate2 wheels on Win/Linux |
| **whisper.cpp** | ggml / C++ (bindings) | Same Whisper family | CLI/bindings; good for embed | Strong for pure C++/portable binary; Python glue thinner |
| **Vosk** | Kaldi | Dedicated RU models (small + big) | Native streaming recognizer | Apache-2.0; big models RAM-heavy (GBs); small model weak WER |
| **T-one** (watchlist) | ONNX streaming 8 kHz | Call-center oriented | True streaming | Worth M4 revisit for live captions; not default for 16 kHz meetings yet |

## 4. Evidence: WER / RTF / memory (literature)

> Numbers below are **not** jazz-scribe acceptance results. Domains differ (read speech, YouTube, calls, webinars). Use as ranking signal only. All production claims need **pending Windows CPU measurement** and **pending real meeting audio**.

### 4.1 Russian accuracy (selected public comparisons)

From [gigastt benchmarks](https://github.com/ekhodzitsky/gigastt/blob/main/docs/benchmarks.md) (Apple M1 CPU, public RU sets; failures included):

| Engine | Clean read WER | Far-field | Phone | YouTube |
|---|---:|---:|---:|---:|
| GigaAM / gigastt family | best / near-best on several RU sets | strong | strong | strong |
| faster-whisper Large-v3 | ~15.5% | ~17.3% | ~24.9% | ~15.5% |
| whisper.cpp Large-v3 | ~15.3% | ~17.9% | ~32.7% | ~22.6% |
| Vosk 0.54 | weaker than GigaAM on most held-out sets | — | — | — |

Held-out highlights (same source): on Common Voice RU, gigastt ~2.6% vs Vosk ~6.1% vs faster-whisper L3 ~5.2%; on ToneWebinars (lecture/webinar — closest public proxy to meetings), faster-whisper L3 ~8.3% beat gigastt ~13% — **reminder that domain matters**; do not overfit to one table.

From onnx-asr [comparison](https://istupakov.github.io/onnx-asr/comparison/) on Russian LibriSpeech (clean read, Ryzen 9800X3D): GigaAM v3 RNN-T ~4.4% WER; Whisper large-v3-turbo ~10% WER.

From production-oriented write-ups (Habr / independent):

- GigaAM v3 often matches or beats Whisper turbo on noisy Russian; Whisper invents text on pure silence much more often (reported 20/20 silence chunks hallucinated vs 0/20 for GigaAM in one public blog test — treat as anecdotal, still directionally useful).
- On weak/old CPUs, GigaAM RTF can rise toward ~0.6–1.2 — **office laptop variance is the main risk**.

Vosk official model card ([alphacephei.com/vosk/models](https://alphacephei.com/vosk/models)):

| Model | Size | Example WER | Runtime RAM (author claim) |
|---|---:|---|---|
| `vosk-model-small-ru-0.22` | 45 MB | Golos crowd ~11.8%; YouTube ~32% | ~300 MB |
| `vosk-model-ru-0.42` | 1.8 GB | Golos crowd ~4.4%; YouTube ~19.5%; calls ~36% | up to multi-GB |

### 4.2 Speed (RTF) and concurrency headroom

Definition: `RTF = processing_time / audio_duration`. Need **pool RTF_sum < 1** with margin, or per-track RTF ≪ 1/N_active.

| Engine (lit.) | Typical CPU RTF | Rough concurrent speech tracks before RTF≈1 |
|---|---|---|
| Vosk small | ~0.03–0.2 | high (10+) if RAM allows |
| GigaAM v3 ONNX (modern x86) | ~0.04–0.1 | ~8–15 theoretical; real pool + GIL/IO lower |
| faster-whisper `small` int8 | ~0.1–0.4 (HW-dependent) | ~2–6 |
| faster-whisper `large-v3-turbo` int8 | ~0.7–1.3 | **~1** — little headroom |
| whisper.cpp large | often faster than FW on some CPUs, still heavy | 1–few |

SYSTRAN faster-whisper README (i7-12700K, 13 min audio, `small`): int8 ~1 m42 s (~RTF 0.13), ~1.5 GB RAM; batching raises RAM sharply.

**Headroom rule of thumb for jazz-scribe:** size the default so that **N=4–6 overlapping speech segments** still finish with RTF_pool < 0.7 on a mid-range office CPU (e.g. 4–8 cores). That pushes default away from Whisper large/turbo-only.

### 4.3 Memory (order of magnitude)

| Config | Peak process RAM (order) |
|---|---|
| Vosk small | ~0.3 GB |
| faster-whisper tiny/base int8 | ~1.0–1.5 GB |
| faster-whisper small int8 | ~1.5 GB |
| GigaAM v3 ONNX | ~1.5–1.7 GB (reports) |
| Vosk big 0.42 | multi-GB (unsuitable as portable default) |
| Whisper medium/large | 2 GB+; worse with beam/batch |

Multiple worker processes × model load is expensive → prefer **one shared model process** + queue of (participant_id, segment) jobs, or one model with serialized decode and parallel VAD/preprocess.

## 5. Local smoke (this VM) — not acceptance

Environment: Linux cloud VM, 4 vCPU, ~16 GB RAM, no GPU.  
Audio: **synthetic** Russian via `espeak-ng` (~4.9 s), 16 kHz mono PCM. **Not** real meeting audio; WER meaningless for product decisions.

| Engine | Model | RTF (wall) | Notes |
|---|---|---:|---|
| Vosk | `small-ru-0.22` | **0.18** | Recognized gist; errors on “встречи и сроки поставки” |
| faster-whisper | `tiny` int8 + VAD | **0.22** | Roughly correct sentence |
| faster-whisper | `base` int8 | **0.10–0.65** | Unstable text on TTS; empty/garbage depending on VAD/beam — **TTS artifact**, not model ranking |

**pending Windows CPU measurement** for the same harness.  
**pending real meeting audio** (recorded consensual test-room PCM per participant).

## 6. Profiles (config knobs)

Proposed config surface (names illustrative):

```yaml
asr:
  engine: gigaam          # gigaam | faster_whisper | vosk | whisper_cpp
  profile: quality        # fast | quality
  language: ru
  sample_rate_hz: 16000
  profiles:
    fast:
      gigaam_variant: e2e_ctc   # or ctc
      # OR faster_whisper_model: small
      beam_size: 1
      max_segment_s: 15
      worker_threads: 2
    quality:
      gigaam_variant: e2e_rnnt
      # fallback_fw_model: large-v3-turbo
      beam_size: 1            # RNNT greedy/default; raise only if measured OK
      max_segment_s: 25
      worker_threads: 2
  vad:
    impl: silero
    threshold: 0.5
    min_silence_ms: 400       # cut after pause; tune 300–800
    speech_pad_ms: 120
    max_speech_s: 30          # hard cap even without pause
    min_speech_ms: 250
  hallucination:
    drop_no_speech_prob_above: 0.6   # Whisper path
    skip_silence_longer_s: 1.0
    blocklist_phrases: ["Продолжение следует", "Субтитры создавал", "Thanks for watching"]
  incremental:
    transcript_jsonl: transcript.jsonl
    fsync: true
```

### Profile intent

- **fast:** maximize concurrent capacity (more speakers / weaker CPU). Prefer GigaAM CTC or FW `small` int8, short max segment, beam 1, fewer threads fighting each other.
- **quality:** maximize Russian WER/CER and punctuation (e2e RNNT). Still VAD-gated; never feed long silence.

Auto-downgrade path (future M4): if queue lag > threshold, switch active profile `quality → fast` and log the event.

## 7. VAD / segmentation approach

**Chosen approach:** **external Silero VAD** on each participant’s 16 kHz mono PCM, then ASR on speech-only chunks.

Why external VAD (not only engine-internal):

1. Shared across GigaAM / Whisper / Vosk backends.
2. Primary defence against Whisper silence hallucinations (do not call ASR on non-speech).
3. Natural incremental boundaries aligned to pauses; plus **max_speech_s** so a continuous monologue still flushes every ~15–30 s (product N).

Pipeline per track:

1. Resample to 16 kHz mono PCM s16le (WebRTC often 48 kHz).
2. Silero streaming iterator → speech intervals with padding.
3. Emit segment when (silence ≥ `min_silence_ms`) OR (speech length ≥ `max_speech_s`) OR (meeting end / track mute end).
4. Energy / VAD gate: if segment RMS or speech probability too low → **write no transcript line** (still optional debug audio keep).
5. Enqueue `(participant_id, t0, t1, pcm)` to ASR worker pool.
6. On result: append JSONL + update rolling `transcript.md`.

faster-whisper path may **also** keep `vad_filter=True` as a second filter when using Whisper; for GigaAM prefer single Silero stage to avoid double-cutting.

## 8. Incremental transcript write

Target artifacts (product): `transcript.jsonl`, `transcript.md`, plus raw per-participant dumps as needed.

**JSONL record (one line per committed segment):**

```json
{"ts":"2026-12-04T12:00:01.234Z","t0":12.40,"t1":18.05,"participant_id":"p_42","participant_name":"Иван","engine":"gigaam","model":"v3-e2e_rnnt","text":"Давайте согласуем срок поставки.","is_partial":false}
```

Rules:

- Append-only JSONL with `fsync` (or flush) after each segment — crash-safe for completed segments.
- `is_partial=true` optional for streaming engines (Vosk/T-one); finalize by rewriting or emitting a superseding line with `replaces` id — **v1 can skip partials** and only commit final VAD segments.
- `transcript.md` regenerated periodically or appended as `[HH:MM:SS] Name: text`.
- Keep PCM segments on disk under `audio/segments/` until meeting end (or rolling retention) for re-ASR / QA.
- Ordering: sort by `t0` when rendering chronological view; writers may complete out of order under a thread pool.

## 9. Hallucination-on-silence mitigations

Whisper-family models commonly emit captions / “продолжение следует” on hush. Mitigations layered:

1. **Do not ASR silence** — Silero + RMS gate (primary).
2. **Strip long internal gaps** before Whisper encode (faster-whisper batched VAD improvements / speech concatenation).
3. Whisper options: `vad_filter=True`, `condition_on_previous_text=False` for short chunks (reduces prompt bleed), optional `hallucination_silence_threshold` with word timestamps.
4. **Post-filters:** empty/near-empty text; no-speech probability; compression ratio / average logprob thresholds; RU/EN blocklist of known junk phrases; reject segments whose text duration implies impossible speaking rate.
5. Prefer **GigaAM** on pure RU meetings where silence robustness matters.
6. Never use previous hallucinated text as the next Whisper initial prompt.

## 10. Architecture sketch

```
WebRTC tracks (per participant)
        │
        ▼
  resample 16 kHz mono
        │
        ▼
   Silero VAD (per track)
        │ speech PCM segments
        ▼
   ASR job queue ──► worker pool (shared ONNX/CT2 model)
        │
        ├─► transcript.jsonl (append + fsync)
        ├─► transcript.md (append/rebuild)
        └─► optional audio/segments/*.wav
```

Interface (Python-oriented, matches packaging spike expectations):

```python
class AsrEngine(Protocol):
    def transcribe_segment(self, pcm_f32: "np.ndarray", *, language: str = "ru") -> AsrResult: ...
```

Implementations: `GigaAmEngine`, `FasterWhisperEngine`, `VoskEngine` (optional).

## 11. Open questions

| ID | Question | Blocks |
|---|---|---|
| Q1 | **pending Windows CPU measurement** of GigaAM ONNX int8 vs faster-whisper `small`/`turbo` on target office CPUs (4/8/16 GB RAM) | Accepting ADR |
| Q2 | **pending real meeting audio** WER on SaluteJazz test-room per-track PCM (3+ speakers, overlap, mute/unmute) | Profile defaults |
| Q3 | ONNX Runtime + GigaAM wheel story inside embeddable/portable Python on Win10/11 without admin | Packaging (ADR 0004) |
| Q4 | One shared model process vs process-per-track for crash isolation | M2 design |
| Q5 | Whether e2e punctuation from GigaAM is enough or LLM post-punctuate | M3 |
| Q6 | License/redistribution of GigaAM weights in offline zip vs first-run download | Legal/privacy review |
| Q7 | 16 kHz vs 8 kHz path if we later add T-one streaming | M4 |
| Q8 | Thread vs process pool under CTranslate2/ONNX GIL and memory duplication | M2/M4 load test |

## 12. Recommendation summary for coordinator

1. **Default (proposed):** GigaAM-v3 `e2e_rnnt` + Silero VAD + append-only `transcript.jsonl`.
2. **fast profile:** GigaAM CTC / faster-whisper `small` int8.
3. **Whisper remains first-class fallback** for mixed RU+EN and packaging familiarity — not the sole CPU default for N-way meetings.
4. **Vosk small** for CI smoke / ultra-light only.
5. Keep ADR **proposed** until Q1–Q2 close; then promote to accepted with measured tables in this doc.

## 13. References

- SYSTRAN faster-whisper README benchmarks (CPU int8 / RAM).
- whisper.cpp vs faster-whisper community timings.
- [onnx-asr benchmarks / comparison](https://istupakov.github.io/onnx-asr/benchmarks/).
- [gigastt docs/benchmarks.md](https://github.com/ekhodzitsky/gigastt/blob/main/docs/benchmarks.md).
- [Vosk models](https://alphacephei.com/vosk/models).
- [salute-developers/GigaAM](https://github.com/salute-developers/GigaAM) (MIT).
- Silero VAD; faster-whisper `vad_filter` / hallucination silence handling.
- Public Habr analyses comparing Whisper vs GigaAM on CPU (methodology caveats apply).
