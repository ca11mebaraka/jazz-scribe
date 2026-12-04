# Bridge ↔ Pipeline IPC (v1)

Status: **M2+**. Transport: **TCP newline JSON** (Python `serve-ingest`, Node bridge) or stdio; framing is identical. WebSocket may be added later without changing the envelope.

## Envelope

One JSON object per line (UTF-8), terminated by `\n`:

```json
{"v":1,"type":"<message_type>","payload":{}}
```

| Field | Meaning |
|-------|---------|
| `v` | Protocol version (`1`) |
| `type` | `event` \| `pcm_frame` \| `shutdown` |
| `payload` | Type-specific object |

## `event`

```json
{
  "ts": "2026-12-04T10:00:01Z",
  "type": "participant_joined",
  "participant_id": "alice",
  "participant_name": "Алиса",
  "detail": {}
}
```

Event `type` values: `meeting_started`, `meeting_ended`, `participant_joined`, `participant_left`, `participant_updated`.

## `pcm_frame`

```json
{
  "participant_id": "alice",
  "seq": 0,
  "sample_rate": 16000,
  "encoding": "pcm_s16le",
  "data_b64": "<base64>"
}
```

PCM is mono signed 16-bit little-endian. Prefer 16 kHz.

## `shutdown`

Empty payload `{}`. Pipeline flushes remaining segments and stops accepting audio.

## Secrets

Frames must never carry `JAZZ_SDK_KEY`, room passwords, or LLM keys.

## Simulator

```bat
python -m jazz_scribe simulate --meeting-id demo
```

Produces `meetings/demo/{participants.json,events.jsonl,transcript.jsonl,transcript.md,run_meta.json}` without a live SaluteJazz room.
