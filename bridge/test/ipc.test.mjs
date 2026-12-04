import test from "node:test";
import assert from "node:assert/strict";
import { encodeEvent, encodePcmFrame, PROTOCOL_VERSION } from "../src/ipc.mjs";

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
