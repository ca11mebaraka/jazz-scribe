# jazz-scribe bridge (SaluteJazz Web SDK)

Node bridge that joins SaluteJazz (or runs `--mock`) and streams **per-participant PCM** + roster events to the Python pipeline over **IPC v1** (TCP newline JSON; see `docs/architecture/ipc.md`).

## Secrets (never commit / never chat)

| Env | Purpose |
|-----|---------|
| `JAZZ_SDK_KEY` | Studio private key (presence+length only in logs) |
| `JAZZ_ROOM_ID` / `JAZZ_CONFERENCE_ID` | Conference id (or parse from `JAZZ_ROOM_URL`) |
| `JAZZ_ROOM_PASSWORD` | Raw room password **or** invite `psw` (auto-decoded) |
| `JAZZ_ROOM_URL` | Full invite URL with optional `?psw=` |
| `JAZZ_SERVER_URL` | Default `https://salutejazz.ru` |
| `JAZZ_BOT_NAME` | Display name (default «Протоколист (запись)») |
| `JAZZ_BRIDGE_DWELL_MS` | How long to stay connected (default 900000) |

Check readiness without joining:

```bash
node src/index.mjs --status-only
```

## Mock (CI / offline)

Terminal 1 — Python ingest + pipeline:

```bat
python -m jazz_scribe serve-ingest --meetings-root meetings --meeting-id live1 --asr mock
```

Terminal 2 — bridge mock:

```bat
cd bridge
npm install
npm run mock -- --port 8765
```

## Live SDK (needs test room via Secrets)

1. Set secrets in Cursor / local env (not chat).
2. `npm install` (pulls `@salutejs/jazz-sdk-web`, `playwright-core`).
3. Install Chromium for Playwright if needed: `npx playwright install chromium`.
4. `npm run build:browser` (bundles SDK host; also `prestart`).
5. Start Python `serve-ingest`, then:

```bat
node src/index.mjs --port 8765
```

Chromium launch notes (automation-only browser, not end-user policy):

- `--disable-web-security` — SDK auth against SaluteJazz backends is not blocked by localhost CORS.
- Playwright’s default `--mute-audio` is **ignored** (`ignoreDefaultArgs`). Leaving it on yields PCM frames with `maxRms=0` and empty transcripts (issue #16).

Recommended runtime: headless Chromium with the options above is enough for capture after #16; headed/Electron remain optional for debugging.

When the bridge reports missing room env, ask the customer to add room id/password or `JAZZ_ROOM_URL` to Secrets (not chat).

Bot disclosure: Web SDK types include `JazzRoomParticipantBot`, but `createSdkToken` has no bot flag — participants see the configured display name (default «Протоколист (запись)»). Bridge events set `bot: true` / `scribeLocal: true` for the local scribe and keep `sdkBot: null` for the SDK field (#18).

## Notes

- Separate tracks: page listens for per-participant audio and posts PCM frames keyed by `participant_id`.
- ToS: official Web SDK path only (no UI scraping).
- Full `createSdkToken` / `loginBySdkToken` / `join` wiring completes against a real Studio key + room.
