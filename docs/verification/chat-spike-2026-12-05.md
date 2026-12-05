# Verification: chat spike live probe (2026-12-05)

Sanitized summary (no secrets). Full analysis: [`docs/design/chat-spike-result-ru.md`](../design/chat-spike-result-ru.md).

## Environment

- `JAZZ_SDK_KEY`: present (length logged only)
- Customer room id/url/password: absent → used `conferences.createRoom`
- `serverUrl`: `https://salutejazz.ru`
- Runtime: Playwright + `/usr/local/bin/google-chrome`, ESM bundle with `chatPlugin`

## Result

`ok: true`

Notable fields:

- `userInfoFeatures.chatAvailable`: true
- `jazzRoomHasSendMessage`: false
- `chat.resolved`: true
- `chat.canSendMessage`: true
- `chat.historyCount`: 0 → after send `historyCountAfterSend`: 1
- `chat.sendOk`: true
- Events after send: `messageSent`, `messageStatus`, `messageReceived`
- Errors: none
