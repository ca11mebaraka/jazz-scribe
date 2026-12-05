---
status: superseded by 0007
date: 2026-12-04
deciders:
  - Audio/ASR engineer (author)
  - Architect (review)
  - Coordinator (accept after Windows + test-room evidence)
consulted:
  - Windows/packaging engineer
  - SaluteJazz / WebRTC engineer
  - QA engineer
tags:
  - m1
  - asr
  - cpu
  - russian
  - vad
---

# ADR 0002: Default CPU ASR engine and profiles (HISTORICAL)

> **Superseded by [ADR-0007](0007-gigaam-ru-auto.md)** (2026-12-05).  
> Текст ниже сохранён как история: GigaAM-v3 / `e2e_*`, Silero-default и turbo-as-primary **не** описывают код v0.1.20+. Актуальные ids: GigaAM `v2_ctc`/`v2_rnnt`, Whisper `balanced→medium`, VAD `energy`, RU `auto` → GigaAM first.


## Context and Problem Statement

jazz-scribe joins SaluteJazz, receives **separate per-participant audio tracks**, and must produce an incremental Russian-first transcript on a **CPU-only** Windows 10/11 portable install (no admin, no GPU by default). Diarization is unnecessary. Processing must keep up when **N participants speak** (overlapping segments), with segments flushed via VAD and/or fixed windows (~10–30 s) so crashes do not lose already-written text.

Which ASR engine and model profiles should we standardize on before M2 pipeline work?

Research basis: [docs/research/asr-cpu.md](../research/asr-cpu.md).

## Decision Drivers

- Russian primary accuracy on meeting-like speech (noise, overlap edges, anglicisms).
- Real-time factor (RTF) with **headroom for concurrent speakers**, not just single-file offline decode.
- Memory fit for 8–16 GB office laptops; portable Python wheels without admin.
- Incremental, crash-safe transcript append (`transcript.jsonl` / `transcript.md`).
- Robustness to **silence / mute** (no Whisper-style caption hallucinations).
- Pluggable engines so we can swap after measurement without rewriting the pipeline.
- Constraint: secrets and confidential meeting audio never enter the repo; benches use public or synthetic samples until a consensual test room exists.

## Considered Options

1. **GigaAM-v3 (ONNX) + Silero VAD** as default, faster-whisper as fallback/multilingual  
2. **faster-whisper (CTranslate2 int8) + Silero VAD** as default, GigaAM as optional quality plugin  
3. **whisper.cpp** as default portable binary engine  
4. **Vosk** (small or big RU) as default streaming engine  

## Decision Outcome

Chosen option: **Option 1 — GigaAM-v3 + Silero VAD as the proposed default**, with faster-whisper retained as a first-class alternate engine and fast-profile option.

Status is **`proposed`**, not `accepted`: evidence is literature-heavy plus a tiny Linux synthetic smoke. Promotion to `accepted` requires **pending Windows CPU measurement** and **pending real meeting audio** WER/RTF tables checked into the research spike.

### 2026-12-05 benchmark update

Synthetic RU CPU benchmark (`docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md`) compared faster-whisper `small` / `medium` / `large-v3-turbo` (int8) and GigaAM-v3 (`onnx-asr`, int8, portable run).

### 2026-12-05 customer decision (turbo primary)

Customer accepted the synthetic WER win of **faster-whisper `large-v3-turbo` int8** as the product default for `balanced` / `quality`, with stronger short-chunk anti-hallucination controls and a ~5 GB RAM warning + auto-fallback.

Profile defaults in code:

- `fast` = faster-whisper `small` int8 (`beam=1`) — kept for low RAM / N-speaker headroom (~1.5 GB RSS)
- `balanced` / `quality` = faster-whisper `large-v3-turbo` int8 (`beam=3`) — best measured synthetic WER (~5.1 GB RSS)
- RAM shortfall or `--asr-low-memory` → auto-fallback `turbo → medium → small`
- GigaAM remains optional when installed (`auto` still prefers it if importable)

### Default model and profiles

| Profile | Engine / model | Rationale |
|---|---|---|
| **default (= balanced / quality)** | faster-whisper **`large-v3-turbo` int8** | Customer decision after synthetic RU bench (best WER); requires ~5 GB RAM and turbo-specific VAD/post-filters |
| **fast** | faster-whisper **`small` int8** `beam_size=1` | Low memory (~1.5 GB) and better concurrent-speaker headroom; do not put turbo here |
| **optional RU plugin** | GigaAM-v3 **`e2e_rnnt`** (ONNX, prefer int8) | Still valuable when packaged; `auto` tries FW first, then GigaAM if installed |
| **RAM fallback** | `medium` then `small` int8 | Triggered by free-RAM probe or `--asr-low-memory` / `--asr-model` |

Vosk `small-ru-0.22` is allowed for CI smoke / extreme low-resource only — **not** a product quality default. Vosk big models are rejected as portable defaults (RAM).

### VAD / segmentation

- **Silero VAD** runs per participant track on 16 kHz mono PCM.
- Emit a segment on pause (`min_silence_ms` ~300–800) or at `max_speech_s` (~15–30).
- Pad speech windows (`speech_pad_ms`); drop sub-`min_speech_ms` blips.
- ASR is invoked only on gated speech; mute/silence produces **no** transcript lines.

### Incremental write

- Append one JSONL object per finalized segment to `transcript.jsonl` with `fsync`/flush.
- Fields at minimum: timestamps, participant id/name, engine/model, text, `is_partial=false` for v1.
- Maintain chronological `transcript.md` (`[time] Name: text`).
- Retain segment audio for reprocessing/QA until meeting retention policy deletes it.
- Shared model + job queue preferred over loading one model copy per speaker.

### Hallucination-on-silence mitigations

1. Never send non-speech to ASR (energy / Silero gate; turbo raises `min_speech_ms`).  
2. On Whisper path: `vad_filter=True` with turbo `vad_parameters`, `condition_on_previous_text=False`, raised `no_speech_threshold`, tightened `compression_ratio_threshold`, and `min_chunk_s` drop for short blips.  
3. Post-filters: empty text, impossible speaking rate (stricter for turbo short chunks), repetition n-gram detector, expanded RU/EN junk phrase blocklist.  
4. GigaAM remains an optional silence-robust plugin when installed.

### Consequences

- Good: Russian-first quality with realistic CPU concurrency budget for multi-speaker meetings.  
- Good: Engine interface keeps faster-whisper/Vosk/whisper.cpp reachable without ADR rewrite.  
- Good: VAD-centered design matches incremental product requirements and crash-safe append.  
- Bad: GigaAM+ONNX packaging must be proven in the no-admin Windows zip (risk owned with packaging ADR).  
- Bad: GigaAM is primarily segment/batch; true low-latency streaming may need T-one or Vosk later (M4).  
- Neutral: Whisper remains essential for multilingual edge cases and as measured backup.  
- Neutral: Until Windows + test-room data lands, operators should treat profiles as provisional.

### Confirmation

- Fitness: bench harness reporting WER, RTF p50/p95, peak RSS for profiles `fast`/`quality` on Windows CPU and on test-room fixtures.  
- Load: N∈{1,2,4,6} overlapping synthetic/real segments must keep queue lag under product threshold.  
- Regression: silence-only fixtures must yield zero transcript lines.  
- ADR may move to `accepted` only after those measurements are recorded in `docs/research/asr-cpu.md`.

## Pros and Cons of the Options

### Option 1 — GigaAM-v3 default + Silero (chosen, proposed)

- Good: Strong Russian WER; favorable CPU RTF/headroom in public benches.  
- Good: Better silence behavior than Whisper in public anecdotes/tests.  
- Good: MIT-licensed upstream; ONNX path fits local CPU.  
- Bad: Windows portable packaging and cold-start not yet measured here.  
- Bad: Segment/batch oriented; streaming story secondary.

### Option 2 — faster-whisper default

- Good: Mature Python API, CTranslate2 int8, built-in Silero hooks, word timestamps.  
- Good: Aligns with early packaging assumptions (CT2 wheels).  
- Bad: `large-v3-turbo` CPU RTF often ~1 → poor N-speaker headroom.  
- Bad: Known silence hallucinations without careful VAD/post-filters.  
- Neutral: Excellent **fallback** and **fast** alternate even if not default.

### Option 3 — whisper.cpp default

- Good: Lean C++ deployment; sometimes faster than CT2 on CPU.  
- Bad: Weaker Python pipeline ergonomics for VAD queue + JSONL service.  
- Bad: Same Whisper RU/hallucination profile as Option 2.  
- Neutral: Keep as optional backend if packaging prefers a single native binary.

### Option 4 — Vosk default

- Good: True streaming; tiny small model; Apache-2.0.  
- Bad: Small model WER too weak for meeting protocols; big model RAM too high.  
- Bad: Vocabulary limits hurt rare terms / names.  
- Neutral: Useful CI smoke engine.

## More Information

- Full comparison, local smoke log, config sketch, and open questions: [docs/research/asr-cpu.md](../research/asr-cpu.md).  
- Packaging interaction: portable Python must ship/run ONNX Runtime and/or CTranslate2 without admin ([ADR 0004](0004-windows-portable-packaging.md) when merged).  
- Audio source assumption: per-participant PCM from SaluteJazz SDK path ([ADR 0001](0001-salutejazz-connection.md) when available).  
- Revisit triggers: failed Windows RTF headroom; test-room WER gap > agreed threshold vs Whisper; ONNX packaging blocker → fall back to Option 2 as default via new ADR supersession.


## Implementation note (code)

Factory `jazz_scribe.asr.build_asr_engine` supports `mock` | `gigaam` | `faster_whisper` | `auto` with VAD gating.
CI defaults to `mock`. Product `auto` prefers **faster-whisper** (turbo profiles), then GigaAM if installed, else mock.
Status stays **proposed** for Windows/live WER tables; profile mapping for FW is customer-accepted (2026-12-05).
