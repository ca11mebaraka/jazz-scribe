# ASR Target Architecture (TO-BE) — Silero VAD ONNX + GigaAM v4 INT8 + ORT

**Status:** proposed research (задача #47). **Не** shipped.  
**Date:** 2026-12-13 (Europe/Moscow).  
**ADR:** [`../adr/0017-asr-gigaam-v4-ort-silero-assessment.md`](../adr/0017-asr-gigaam-v4-ort-silero-assessment.md).  
**Assessment:** [`../design/ASR_MIGRATION_ASSESSMENT.md`](../design/ASR_MIGRATION_ASSESSMENT.md).

## 1. Goal pipeline

```text
Individual participant PCM streams (16 kHz s16le)
  → Audio normalization (existing prepare_pcm_for_asr)
  → Silero VAD ONNX (independent recurrent state per stream_id)
  → Speech segment builder (pre-roll / post-roll / min speech / max length)
  → Centralized ASR queue (fair, bounded, no silent drop)
  → ASR Scheduler (Eco / Balanced / Performance profiles)
  → Shared GigaAM v4 RNN-T INT8 (ONNX Runtime CPUExecutionProvider)
       one logical provider; optional multi-session for RNNT graph parts
  → Transcript normalization + existing polish (glossary → numbers)
  → Speaker ID + timestamps → meetings/<id>/ transcript*
```

Hypothesis to **verify** (owner brief): lower RAM / distro size / ops complexity without material WER loss.

| Spike | What was measured | Cite |
|-------|-------------------|------|
| #46 ([PR #247](https://github.com/ca11mebaraka/jazz-scribe/pull/247)) | HF/transformers v3/v4 batch vs portable v2 — **not** ORT INT8 | `docs/research/gigaam-v2-v3-v4-spike-ru.md` (branch `spike/gigaam-v2-v3-v4`) |
| #47 (this pack) | **ORT** FP32/INT8 (+ Silero) via `onnx_asr` on Linux synthetic | [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json); store README `internal/task47-spike/README.md` |

Do not read «ORT INT8 not measured» from #46 into the #47 status — #47 **did** measure community ORT INT8 (untrusted provenance).

## 2. Component map vs AS-IS

| Component | AS-IS (cite) | TO-BE | Disposition after confirmed migration |
|-----------|--------------|-------|----------------------------------------|
| Per-participant PCM | Bridge → ingest TCP IPC v1.1 (`docs/architecture/README.md` live flow) | Keep | **preserve** |
| Energy VAD | `src/jazz_scribe/vad.py:11-31` default | Keep as fallback | **preserve** |
| Silero via `torch.hub` | `vad.py:40-71`, opt-in `JAZZ_SILERO` | Replace with ONNX-only Silero | **replace** (path) |
| Utterance segmenter | `VadUtteranceSegmenter` `segmenter.py:110+` | Adapt thresholds / pre-post roll | **adapt** |
| GigaAM PyTorch v2 | `gigaam_engine.py`, `config.py:84-91` | Shared ORT INT8 v4 RNNT | **replace** (engine); keep until equivalence |
| faster-whisper | EN / fallback (`factory.py`) | Keep for non-RU / rollback | **preserve** |
| Backlog ASR queue | `pipeline.py:218-219`, soft cap `max_queued_audio_seconds` default 300 (`:107`, `:172-173`) | Explicit fair queue + crash dump | **adapt** |
| Longform chunk 20 s / overlap / pause-snap | `config.py:72-78`, ADR-0015 | Re-evaluate vs v4 streaming/ONNX FC | **adapt** or **replace** |
| Polish glossary/numbers | ADR-0008, `config.py:67-71` | Keep after ASR | **preserve** |
| PyTorch CPU in portable zip | `package-windows.ps1:387-397` | Goal: no required PyTorch in production distro | **remove** only after ORT path proven |

## 3. Silero VAD ONNX (design constraints)

| Topic | Target | Source class |
|-------|--------|--------------|
| Runtime | `onnxruntime` `CPUExecutionProvider` only | Official Silero: ONNX possible without torch if wrappers adapted — https://github.com/snakers4/silero-vad (README Dependencies / onnx extras; discussion #569, 2024-11) |
| Audio | 16 kHz mono float32 windows | Product PCM already 16 kHz (`architecture/README.md`); Silero 16k window **512** samples / context **64** — LiveKit onnx_model pattern (public); **hypothesis** until local spike measures |
| Session reuse | One ORT session; **state (h/c + context) per stream_id** | Mixing recurrent state across participants **forbidden** (owner §5.1); Silero maintainers: model semi-recurrent, pass state explicitly — https://github.com/snakers4/silero-vad/discussions/570 (2024-11) |
| Threads | `intra_op=1`, `inter_op=1`, spinning off preferred | Same discussion #570; aligns with Eco/Balanced profiles (owner §7) |
| AS-IS gap | Current `SileroVad` loads via **torch.hub** (`vad.py:43-47`) and needs torch | Must not call Hub at runtime in portable (privacy / DLP) |

Pre-roll / post-roll / min silence / anti word-cut: **engineering hypothesis** — calibrate on synthetic fixtures only (`selftest/fixtures/`); real meetings forbidden (owner privacy).

## 4. Shared GigaAM v4 INT8 + ORT

| Topic | Fact / plan | Source |
|-------|-------------|--------|
| Model family | v4 Zapformer dual-head RNNT/CTC; MIT | https://huggingface.co/ai-sage/GigaAM-v4 (retrieved 2026-12-13); https://github.com/salute-developers/GigaAM/ |
| Official ONNX | `model.to_onnx` / `load_onnx` / `infer_onnx` (full-context or streaming) | HF GigaAM-v4 «ONNX» section (same date) |
| INT8 artifacts | **Not** published as trusted product weights in jazz-scribe | Untrusted 3rd-party INT8 **must not** ship (owner §5.2). Need reproducible quantization from official export — **blocked until spike** |
| ORT deps | HF lists `onnx` + `onnxruntime` (no version pin on HF page); git GigaAM 1.0.0 pins `onnxruntime==1.23.*` | https://raw.githubusercontent.com/salute-developers/GigaAM/main/pyproject.toml (retrieved 2026-12-13) |
| Portable conflict | Today `onnxruntime==1.17.3`, `gigaam==0.1.0`, torch 2.5.1 | `requirements/portable-constraints.txt:31,46`; `package-windows.ps1:387-390` |
| Thread safety | One logical provider; serialize `transcribe` like today (`pipeline.py:211-213`) or dedicated worker process | AS-IS lock = **measurement of need**; process isolation = **hypothesis** trade-off |
| Batching | Optional later | **hypothesis** — RNNT decode may limit batch gains |

Primary candidate: **RNN-T INT8** until CTC INT8 bench says otherwise (owner §5.2). Spike #46 batch HF (not ORT): `v4_ctc` fastest RTF; `v2_rnnt` best WER on synthetic.

## 5. Centralized queue contract

Required attributes (owner §5.3):  
`meeting_id`, `participant_id`, `stream_id`, `segment_id`, `sequence_number`, `start_timestamp`, `end_timestamp`, `audio_duration`, `enqueue_timestamp`, `audio_payload` **or** local file ref.

Policies (design; implement only after owner GO):

- Soft size limit + **visible** backpressure (AS-IS already drops oldest on overflow — `pipeline.py:172-173`, `_lost_audio_seconds` / `_overflow_drop_count` — TO-BE must not silently lose without metrics/alerts).
- Fairness across `participant_id` (round-robin or deficit); no starvation under concurrent speech.
- Preserve chronology per participant; global merge by timestamp for transcript.
- On inference error: retry budget + poison-segment quarantine to disk; never drop without log.
- Crash: flush unfinished segments to `meetings/<id>/deferred_pcm/` (AS-IS already has deferred WAV path — `pipeline.py:149-151`, `:682+`).

## 6. Profiles (hypotheses — tune experimentally)

| Profile | intra-op | Priority class | Notes |
|---------|----------|----------------|-------|
| Eco | 2 | Below Normal | Default for 16 GB shared laptop |
| Balanced | 4 | Below Normal | Aligns with spike 4-thread runs |
| Performance | ≤8 | Normal | Cap by physical cores −1 |

`inter_op=1`; INT8; VAD on; spinning off/configurable. Auto-downgrade under host CPU contention without dropping audio (extend AS-IS lag→profile step — `profiles.py` / pipeline lag).

## 7. Diagram

```mermaid
flowchart LR
  subgraph Streams
    P1[PCM stream 1]
    P2[PCM stream N]
  end
  subgraph VAD
    V1[Silero state 1]
    V2[Silero state N]
  end
  SB[Segment builder]
  Q[Central ASR queue]
  SCH[Scheduler + profiles]
  ORT[Shared GigaAM v4 INT8 ORT]
  POL[Polish]
  OUT[Transcript + timestamps]

  P1 --> V1 --> SB
  P2 --> V2 --> SB
  SB --> Q --> SCH --> ORT --> POL --> OUT
```

## 8. Explicit non-goals (this docs PR)

- No production code change; no default swap; no version bump.
- No Windows PS 5.1 packaging proof in this environment — **BLOCKED / NOT RUN**.
