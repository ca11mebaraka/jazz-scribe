/** IPC v1 framing compatible with docs/architecture/ipc.md */

export const PROTOCOL_VERSION = 1;

export function encodeMessage(type, payload) {
  return (
    JSON.stringify({ v: PROTOCOL_VERSION, type, payload }) + "\n"
  );
}

export function encodeEvent(partial) {
  return encodeMessage("event", {
    ts: partial.ts || new Date().toISOString(),
    type: partial.type,
    participant_id: partial.participant_id ?? null,
    participant_name: partial.participant_name ?? null,
    detail: partial.detail || {},
  });
}

export function encodePcmFrame({ participant_id, seq, sample_rate, pcm16_le }) {
  return encodeMessage("pcm_frame", {
    participant_id,
    seq,
    sample_rate,
    encoding: "pcm_s16le",
    data_b64: Buffer.from(pcm16_le).toString("base64"),
  });
}

export function encodeShutdown() {
  return encodeMessage("shutdown", {});
}
