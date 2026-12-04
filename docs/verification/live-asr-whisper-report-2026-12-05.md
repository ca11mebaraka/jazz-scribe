# Live faster-whisper verification (Europe/Moscow 00:33+)

- Branch / PR: `cursor/live-asr-whisper-752b` / #21
- Meeting: `live-asr-whisper-1`
- ASR: `faster_whisper` profile `fast` → model `small`, device `cpu`, `compute_type=int8`
- Model cache: `$JAZZ_SCRIBE_HOME/models/faster-whisper` (portable, no admin)
- LLM protocol: `none` / extractive
- Evidence: [`live-asr-whisper-2026-12-05/live-asr-whisper-1/`](live-asr-whisper-2026-12-05/live-asr-whisper-1/)

## Results

| Check | Result |
|-------|--------|
| Join + disclosure name | Pass — «Протоколист (запись)» |
| Local bot mark (#18) | Pass for jazz-scribe events — `bot: true` / `scribeLocal: true` after sync; `sdkBot: null` |
| Non-zero remote PCM | Pass — Nikolay maxRms≈0.052 |
| Real ASR transcript (not mock) | Pass — engine `faster_whisper` / model `small` |
| Two remote participant ids | **Partial** — roster had only **Nikolay** + bot; second human not seen as separate id |
| `protocol.md` | Pass — extractive from real transcript |
| Chunk latency / CPU metrics | Pass — `asr_chunk` events + `metrics.json` |

## Transcript sample (real)

```text
[2026-12-04T21:33:50Z] Nikolay: как тебе получается
[2026-12-04T21:33:55Z] Nikolay: сроватит текст
[2026-12-04T21:34:00Z] Nikolay: Как вы думаете?
[2026-12-04T21:34:01Z] Nikolay: transcribing this text.
[2026-12-04T21:34:04Z] Nikolay: Сверху. Сверху.
```

Quality (subjective): usable for smoke; `small`/int8 shows RU WER artifacts (e.g. «сроватит» likely «схватывает») and occasional EN code-switch. Not production WER.

## Metrics (non-empty chunks only)

| Metric | min | median | max |
|--------|-----|--------|-----|
| latency_ms (2 s window) | 575 | 2386 | 5286 |
| RTF | 0.29 | 1.19 | 2.64 |
| cpu_seconds / chunk | 1.76 | 5.74 | 13.3 |

Empty VAD-gated chunks: 55 / 60 (latency ~1–2 ms). Under speech, RTF often >1 on this VM → backlog risk for multi-speaker; profile downgrade path exists.

## Timeline (MSK)

| Local time | Event |
|------------|-------|
| 00:33:17 | join; bot + Nikolay |
| 00:33:17 | `participant_updated` local bot mark |
| 00:33:50–00:34:04 | 5 real transcript lines |
| 00:35 | stop; extractive `protocol.md` |

## Follow-ups

- Second remote participant id not observed in this window (customer may have spoken from one client).
- Consider larger model / GigaAM for RU WER; keep `small` for fast portable default.
- RTF>1 under load → keep lag-based profile downgrade; optional longer windows.
