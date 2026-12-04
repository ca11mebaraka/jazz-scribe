# Live join verification report (#4)

- Date: 2026-12-04 (Europe/Moscow)
- Branch: `cursor/live-join-verification-752b`
- Base commit before changes: `3c50e32`
- ASR: `mock` + energy VAD; browser: Playwright Chromium headless
- Room: `<room-url>` (id/password only via session env / Secrets; not recorded here)
- Evidence (sanitized): [`live-join-2026-12-04/`](live-join-2026-12-04/)

## `--status-only` (presence)

```json
{
  "JAZZ_SDK_KEY": true,
  "JAZZ_SDK_KEY_length": 476,
  "JAZZ_ROOM_ID": true,
  "JAZZ_ROOM_PASSWORD": true,
  "JAZZ_SERVER_URL": "https://salutejazz.ru"
}
```

## What was verified

| Check | Result | Evidence |
|-------|--------|----------|
| SDK key present | Pass | status-only length 476 |
| Join UI-created room (not via SDK createRoom) | Pass | `get_details_ok` + `connected`; preconnect 200 after decoding invite `psw` |
| Bot display name | Pass | «Протоколист (запись)» in roster |
| Lobby block | Pass / N/A | Join without waiting; `lobbyEnabled` null |
| Customer participants visible | Pass (run3) | Roster: Nikolay, Николай Мелихов (Sber2b), bot |
| Separate remote audio `MediaStream` | Partial pass | `addTrack` / `audio_track` with `hasStream: true`, `trackCount: 1` for remote id |
| PCM frames keyed by participant | Partial | 112 frames for one remote participant (run3) |
| Non-silent PCM / ASR transcript | Fail | `pcm_stats.maxRms: 0` throughout; `transcript.md` empty |
| Two simultaneous speakers → two PCM | Not completed | Only one remote track produced energy-bearing opportunity; RMS stayed 0 |
| Reconnect | Not completed | Not exercised in this window |
| `protocol.md` after stop | Pass (empty content) | Extractive protocol with empty transcript |
| Secrets in logs/artifacts | Pass | No key/password/`<room-url>` values in committed evidence |

## Timeline (Europe/Moscow)

### Run `live-accept-1` (first dwell)

| Local time | Event |
|------------|-------|
| 23:47:29 | `meeting_started`, bot joins |
| 23:47:35 | bot `participant_joined` («Протоколист (запись)») |
| 23:49:03 | remote `audio_track` `nTma58uU` (`hasStream: true`) — **no** matching `participant_joined` (roster gap in first build) |
| 23:50:31 | `meeting_ended`; transcript empty |

Customer speech around 23:50 overlaps end of this run: track appeared, but no roster name and no transcript.

### Run `live-accept-3` (after roster sync fix; speech window 23:50–23:53)

| Local time | Event |
|------------|-------|
| 23:52:27 | join again |
| 23:52:33 | roster sync count=3: bot, **Nikolay**, **Николай Мелихов (Sber2b)** |
| 23:52:41 | remote audio track `Py9V8zR1` `hasStream: true` |
| 23:52:42–23:53:07 | `pcm_stats` frames 1→100, **`maxRms: 0`**, `ctxState: running` |
| 23:53:10 | `meeting_ended`; `pcmParticipants: 1`; transcript empty; protocol written |

## Root causes / findings

1. **Invite `?psw=` ≠ SDK `password`.** URL query uses SaluteJazz web codec (`sberdevices-prefix` XOR + base64). Passing `psw` verbatim → `WRONG_PASSWORD` / `openConnection`. Bridge now decodes via `psw_codec.mjs` and accepts `JAZZ_ROOM_URL`.
2. **CORS on localhost.** Chromium needs `--disable-web-security` for SDK login against `bk.salutejazz.ru` from a local bridge origin.
3. **Control experiment:** SDK `createRoom` + join of *that* room succeeded with the same Studio key — key/tariff OK.
4. **Headless PCM silence:** ScriptProcessor runs (`ctxState: running`, frames > 0) but RMS stays 0 → energy VAD drops all segments → empty transcript. Blocks live ASR acceptance until capture path is fixed (AudioWorklet / headed / Electron).
5. **SDK `bot` field** on local participant remained `null`; disclosure relies on display name only.

## Code delivered with this verification

- Real SDK join host (`bridge/browser/join_host.mjs` + Playwright session)
- `psw` codec + `JAZZ_ROOM_URL` parsing
- Roster sync of participants already in the room
- PCM/frame stats in `events.jsonl` / meeting_ended summary
- Ingest best-effort `protocol.md` on Ctrl+C
- Runbook / bridge README updates

## Follow-up issues (to open)

- Headless/remote PCM silence (`maxRms=0`) blocking ASR
- Mark bot participant type if SDK allows; document disclosure-only fallback
- Live two-speaker PCM separation retest after PCM fix
- Optional: TCP reconnect live drill
