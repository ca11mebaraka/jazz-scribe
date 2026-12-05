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

## `run_selftest_audio_spike.mjs` (issue #72)

Headless dual-participant probe: speaker publishes WebAudio `MediaStreamDestination`
via `setUserAudioInput`; scribe measures remote PCM (`maxRms`).

Requires:

- `JAZZ_SDK_KEY` in env (Cursor Secrets). Never paste into chat/logs.
- Optional: `JAZZ_ROOM_ID` + `JAZZ_ROOM_PASSWORD` or `JAZZ_ROOM_URL`. If absent, creates a temporary room with `conferences.createRoom` and ends it on leave.
- System Chrome or Playwright Chromium (`CHROME_PATH` / `PLAYWRIGHT_CHROMIUM`).
- Optional timing: `SELFTEST_PUBLISH_MS` (default 12000), `SELFTEST_CAPTURE_MS` (default 16000).

```bash
cd bridge
npx esbuild scripts/selftest_audio_spike_host.mjs --bundle --format=esm --platform=browser \
  --outfile=/tmp/selftest_audio_spike_host.esm.js --log-override:direct-eval=silent
node scripts/run_selftest_audio_spike.mjs
```

Do **not** pass `--use-fake-device-for-media-stream` on the scribe (see `browser_launch.mjs`).
Path C (MediaStreamDestination) is the default and was confirmed live.

Report: `docs/design/selftest-spike-result-ru.md`.

## `run_selftest_dual_join.mjs` (issue #73)

Production dual-join harness on path C: two Playwright contexts, `createRoom`,
disclosure names «Спикер (самотест)» / «Протоколист (запись)», leave + `endConference`.
Reuses the spike host bundle; short publish/capture by default.

```bash
cd bridge
node scripts/run_selftest_dual_join.mjs
```

Or from portable zip / venv:

```bat
jazz-scribe.cmd selftest-dual-join
```

Skip when `JAZZ_SDK_KEY` absent (exit 2). Do not enable fake-device on the scribe.
