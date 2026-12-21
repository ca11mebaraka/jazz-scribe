# Bridge ↔ Pipeline IPC (v1.1)

Status: **M2+ / chat epic #61**. Transport: **TCP newline JSON** (Python `serve-ingest`, Node bridge) or stdio; framing is identical. WebSocket may be added later without changing the envelope.

Protocol field `v` stays **`1`** (backward compatible). v1.1 adds:

- extended `event.type` values for chat / scribe;
- message type `control` (**python → bridge**);
- **duplex** TCP: both sides read and write newline-JSON on the same socket.

Older bridges that only write still work; they simply never receive `control`. Unknown envelope `type` / control `action` values must be **ignored safely** (log + continue).

## Envelope

One JSON object per line (UTF-8), terminated by `\n`:

```json
{"v":1,"type":"<message_type>","payload":{}}
```

| Field | Meaning |
|-------|---------|
| `v` | Protocol version (`1`) |
| `type` | `event` \| `pcm_frame` \| `shutdown` \| `control` |
| `payload` | Type-specific object |

## Directions

| `type` | Direction | Notes |
|--------|-----------|-------|
| `event` | bridge → python | Roster, chat, scribe audit |
| `pcm_frame` | bridge → python | Unchanged; python may drop while `paused` |
| `shutdown` | bridge → python | Flush + stop |
| `control` | **python → bridge** | `chat_send`, `leave_room`, `set_pcm_capture`, `set_display_name`, `ack` |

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

### Roster / session `type` values

`meeting_started`, `meeting_ended`, `room_ended`, `participant_joined`, `participant_left`, `kicked`, `participant_updated`, `bridge_reconnected`. `kicked` is a leave: the roster sets `left_at`, and the next join of that id increments `rejoin_count`.

Roster merge (`src/jazz_scribe/roster.py`): prefer stable `identity`/`userId` from the bridge snapshot. Name-only merge runs after leave→join within 30 minutes (normalized key: casefold, ё→е, Cyrillic→Latn, sorted tokens). If a new session joins **before** the old id leaves, name-only merge waits until that leave and only then folds a unique same-name survivor whose join overlapped the leave by ≤60 s. Two live people with the same display name stay separate. The local scribe (`detail.scribeLocal` / `isLocal` / `local`) is omitted from `participants.json`. After process resume, in-room session ids are restored from `events.jsonl` so a live alias leave still closes the canonical row.

**Residual risk.** Without a stable `identity`/`userId`, two different guests who share a display name and whose leave/join overlap within 60 s can be merged. Prefer SDK identity when the room provides it.

| type | Meaning |
|------|---------|
| `room_ended` | Room closed on the SaluteJazz side (`detail.reason`: `callEnd` \| `destroy` \| `disconnected`). Written to `events.jsonl`. Does **not** by itself call pipeline `finish()` — session teardown still goes through `meeting_ended` + `shutdown` after the bridge dwell race ends. |

**Why `leave` / `localEnd` does not end the session.** In `join_host.mjs`, SDK `leave` with reason `callEnd` calls `markRoomEnded`; reasons `destroy` and `disconnected` do the same. Reason `localEnd` (our own leave via control `leave_room`) is intentionally ignored for session stop — otherwise the dwell race would abort as soon as we started leaving and the final audio / flush window would be lost (`bridge/browser/join_host.mjs` `unsubLeave` / `markRoomEnded`; `bridge/src/sdk_session.mjs` known event set includes `room_ended`).

### Page → session signal (not a TCP envelope `type`)

Inside the bridge, the Chromium page talks to `sdk_session.mjs` via Playwright `jazzScribeSend`. Message `{ type: "leave_requested", reason }` is **not** an IPC envelope on the TCP socket: `markRoomEnded` emits TCP `event`/`room_ended`, then sends `leave_requested` so `sessionHooks.leaveRequested = true` and the dwell `Promise.race` (default `JAZZ_BRIDGE_DWELL_MS` = 900 000, polled every 200 ms) exits without waiting for the full timer. The dwell timer remains the fallback if the SDK never signals room end.

### Chat / scribe `type` values (v1.1)

| type | `detail` (minimum) |
|------|--------------------|
| `chat_message` | `message_id`, `text`, `created_at`, `reply_to_id?`, `is_private?`, `source?` |
| `chat_message_edited` | `message_id`, `text`, `edited_at` (optional in v1 — SDK may not emit) |
| `chat_message_deleted` | `message_id`, `deleted_at` (optional in v1) |
| `scribe_command` | `raw`, `command`, `args`, `accepted`, `reason?` |
| `scribe_state` | `recording_state`: `recording` \| `paused` \| `leaving` \| `left` |
| `scribe_reply` | `text`, `in_reply_to_command?` |
| `chat_gap` | best-effort gap after reconnect |

Author of a chat/command event uses the usual `participant_id` / `participant_name` fields.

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

PCM is mono signed 16-bit little-endian. **Contract rate: 16 kHz.**

Bridge capture must resample WebRTC/Opus hardware rates (often **48 kHz**) to
16000 before tagging `sample_rate`. Python still runs `prepare_pcm_for_asr`
(mono + resample) as a safety net and logs `sample_rate_mismatch` once when a
frame rate ≠ 16000.

## `shutdown`

Empty payload `{}`. Pipeline flushes remaining segments and stops accepting audio.

## `control` (python → bridge)

```json
{
  "action": "chat_send",
  "text": "⏸ Запись на паузе."
}
```

| `action` | Fields | Meaning |
|----------|--------|---------|
| `chat_send` | `text` (string) | Send text into room chat (or mock/fallback) |
| `leave_room` | `end_conference?` (bool) | Leave / end room, then bridge shutdown |
| `set_pcm_capture` | `enabled` (bool) | Pause/resume PCM emit from bridge |
| `set_display_name` | `name` (string) | Live rename via Next `updateParticipantName` + room-context `setUserName` (public `JazzRoom` has no rename API); result → `bridge_status` `display_name_set`/`failed` |
| `ack` | `of?`, `ok?` | Optional acknowledgement |

Bridge handlers for unknown `action` values: log and ignore (do not crash the session).

## Secrets

Frames must never carry `JAZZ_SDK_KEY`, room passwords, or LLM keys.

## Simulator / mock

```bat
python -m jazz_scribe simulate --meeting-id demo
```

```bat
node bridge/src/index.mjs --mock
```

Mock bridge may inject synthetic `chat_message` events; control replies are handled in-process when duplex is attached.

## Design reference

[`docs/design/chat-and-control-ru.md`](../design/chat-and-control-ru.md) §4.2; ADR-0006.
