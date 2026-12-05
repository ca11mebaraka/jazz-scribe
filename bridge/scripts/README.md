# Bridge probe scripts

## `run_chat_spike.mjs` (issue #62)

Headless capability probe for SaluteJazz text chat via `chatPlugin`.

Requires:

- `JAZZ_SDK_KEY` in env (Cursor Secrets). Never paste into chat/logs.
- Optional: `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD` or `JAZZ_ROOM_URL`. If absent, creates a temporary room with `conferences.createRoom` and ends it on leave.
- Dev dependency present while probing: `npm i --no-save @salutejs/jazz-sdk-web-plugins@26.11.23` (not a product dependency until #67).
- System Chrome or Playwright Chromium (`CHROME_PATH` / `PLAYWRIGHT_CHROMIUM`).

```bash
cd bridge
npm i --no-save @salutejs/jazz-sdk-web-plugins@26.11.23
npx esbuild scripts/chat_spike_host.mjs --bundle --format=esm --platform=browser \
  --outfile=/tmp/chat_spike_host.esm.js --log-override:direct-eval=silent
node scripts/run_chat_spike.mjs
```

Report: `docs/design/chat-spike-result-ru.md`.
