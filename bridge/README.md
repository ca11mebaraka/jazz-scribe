# jazz-scribe bridge (SaluteJazz Web SDK)

Node bridge that joins SaluteJazz (or runs `--mock`) and streams **per-participant PCM** + roster events to the Python pipeline over **IPC v1** (TCP newline JSON; see `docs/architecture/ipc.md`).

## Secrets (never commit / never chat)

| Env | Purpose |
|-----|---------|
| `JAZZ_SDK_KEY` | Studio private key (presence+length only in logs) |
| `JAZZ_ROOM_ID` / `JAZZ_CONFERENCE_ID` | Conference id |
| `JAZZ_ROOM_PASSWORD` | Room password |
| `JAZZ_SERVER_URL` | Default `https://salutejazz.ru` |
| `JAZZ_BOT_NAME` | Display name (default «Протоколист (запись)») |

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
4. Start Python `serve-ingest`, then:

```bat
node src/index.mjs --port 8765
```

When the bridge reports missing room env, ask the customer to add `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD` to Secrets.

## Notes

- Separate tracks: page listens for per-participant audio and posts PCM frames keyed by `participant_id`.
- ToS: official Web SDK path only (no UI scraping).
- Full `createSdkToken` / `loginBySdkToken` / `join` wiring completes against a real Studio key + room.
