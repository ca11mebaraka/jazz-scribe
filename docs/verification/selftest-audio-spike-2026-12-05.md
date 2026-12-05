# Verification: selftest audio publish spike (2026-12-05)

Sanitized summary (no secrets). Full analysis: [`docs/design/selftest-spike-result-ru.md`](../design/selftest-spike-result-ru.md).

## Environment

- `JAZZ_SDK_KEY`: present (length logged only)
- Customer room id/url/password: absent → used `conferences.createRoom`
- `serverUrl`: `https://salutejazz.ru`
- Runtime: Playwright + `/usr/local/bin/google-chrome`, two contexts, ESM host bundle
- Launch: ignore `--mute-audio`; `--use-fake-ui-for-media-stream`; no `--use-fake-device-for-media-stream`

## Result

`ok: true`, verdict: **yes** (path C)

Notable fields:

- Speaker: `setUserAudioInput` + `muteAudioInput(false)`; local maxRms ≈ 0.248
- Scribe: remote track via `addTrack`; remote maxRms ≈ 0.248; frames > 0
- Roster: «Спикер (самотест)» visible to scribe
- `latencyToFirstEnergyMs` ≈ 2046 (after capturer attach)
- Echo: scribe `isAudioInputMuted === true`; no local capturers
- Errors: none
