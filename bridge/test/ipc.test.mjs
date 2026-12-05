import test from "node:test";
import assert from "node:assert/strict";
import {
  PROTOCOL_VERSION,
  encodeEvent,
  encodePcmFrame,
  encodeControl,
  encodeChatMessageEvent,
  decodeMessage,
  decodeControlPayload,
  MSG_CONTROL,
  CONTROL_CHAT_SEND,
  CONTROL_SET_DISPLAY_NAME,
  KNOWN_CONTROL_ACTIONS,
} from "../src/ipc.mjs";

test("event frame is protocol v1 json line", () => {
  const line = encodeEvent({ type: "meeting_started" });
  assert.equal(line.endsWith("\n"), true);
  const obj = JSON.parse(line);
  assert.equal(obj.v, PROTOCOL_VERSION);
  assert.equal(obj.type, "event");
  assert.equal(obj.payload.type, "meeting_started");
});

test("pcm frame carries base64 payload", () => {
  const pcm = Buffer.from([0, 1, 2, 3]);
  const line = encodePcmFrame({
    participant_id: "alice",
    seq: 1,
    sample_rate: 16000,
    pcm16_le: pcm,
  });
  const obj = JSON.parse(line);
  assert.equal(obj.type, "pcm_frame");
  assert.equal(obj.payload.encoding, "pcm_s16le");
  assert.equal(Buffer.from(obj.payload.data_b64, "base64").equals(pcm), true);
});

test("pcm frame sample_rate tags bridge→Python contract rates", () => {
  for (const rate of [8000, 16000, 24000, 44100, 48000]) {
    const line = encodePcmFrame({
      participant_id: "bob",
      seq: rate,
      sample_rate: rate,
      pcm16_le: Buffer.alloc(32),
    });
    const obj = JSON.parse(line);
    assert.equal(obj.payload.sample_rate, rate);
  }
});

test("control chat_send roundtrip", () => {
  const line = encodeControl(CONTROL_CHAT_SEND, { text: "status ok" });
  const { type, payload } = decodeMessage(line);
  assert.equal(type, MSG_CONTROL);
  const { action, rest } = decodeControlPayload(payload);
  assert.equal(action, CONTROL_CHAT_SEND);
  assert.equal(rest.text, "status ok");
  assert.equal(KNOWN_CONTROL_ACTIONS.has(action), true);
});

test("control set_display_name is known", () => {
  const line = encodeControl(CONTROL_SET_DISPLAY_NAME, { name: "🔴 Протоколист (запись)" });
  const { type, payload } = decodeMessage(line);
  assert.equal(type, MSG_CONTROL);
  const { action, rest } = decodeControlPayload(payload);
  assert.equal(action, CONTROL_SET_DISPLAY_NAME);
  assert.equal(rest.name.startsWith("🔴"), true);
  assert.equal(KNOWN_CONTROL_ACTIONS.has(CONTROL_SET_DISPLAY_NAME), true);
});

test("chat_message event helper", () => {
  const line = encodeChatMessageEvent({
    message_id: "m1",
    text: "hi",
    created_at: "2026-12-05T10:00:00Z",
    participant_id: "alice",
    participant_name: "Алиса",
    source: "mock",
  });
  const { type, payload } = decodeMessage(line);
  assert.equal(type, "event");
  assert.equal(payload.type, "chat_message");
  assert.equal(payload.detail.message_id, "m1");
});

test("decode rejects bad version", () => {
  assert.throws(() => decodeMessage('{"v":99,"type":"event","payload":{}}\n'));
});
