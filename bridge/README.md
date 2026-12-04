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

Chromium is launched with `--disable-web-security` so SDK auth against SaluteJazz backends is not blocked by localhost CORS (automation-only browser).

When the bridge reports missing room env, ask the customer to add room id/password or `JAZZ_ROOM_URL` to Secrets (not chat).

## Notes

- Separate tracks: page listens for per-participant audio and posts PCM frames keyed by `participant_id`.
- ToS: official Web SDK path only (no UI scraping).
- Full `createSdkToken` / `loginBySdkToken` / `join` wiring completes against a real Studio key + room.
