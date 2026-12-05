/** IPC v1.1 framing compatible with docs/architecture/ipc.md */

export const PROTOCOL_VERSION = 1;

export const MSG_EVENT = "event";
export const MSG_PCM_FRAME = "pcm_frame";
export const MSG_SHUTDOWN = "shutdown";
export const MSG_CONTROL = "control";

export const KNOWN_MESSAGE_TYPES = new Set([
  MSG_EVENT,
  MSG_PCM_FRAME,
  MSG_SHUTDOWN,
  MSG_CONTROL,
]);

export const CONTROL_CHAT_SEND = "chat_send";
export const CONTROL_LEAVE_ROOM = "leave_room";
export const CONTROL_SET_PCM_CAPTURE = "set_pcm_capture";
export const CONTROL_SET_DISPLAY_NAME = "set_display_name";
export const CONTROL_ACK = "ack";

export const KNOWN_CONTROL_ACTIONS = new Set([
  CONTROL_CHAT_SEND,
  CONTROL_LEAVE_ROOM,
  CONTROL_SET_PCM_CAPTURE,
  CONTROL_SET_DISPLAY_NAME,
  CONTROL_ACK,
]);

export function encodeMessage(type, payload) {
  return (
    JSON.stringify({ v: PROTOCOL_VERSION, type, payload }) + "\n"
  );
}

/**
 * Decode one newline-framed envelope. Throws on invalid framing.
 * Unknown ``type`` / control ``action`` values are returned as-is (forward-compat).
 */
export function decodeMessage(line) {
  const text = String(line ?? "").trim();
  if (!text) throw new Error("empty frame");
  let envelope;
  try {
    envelope = JSON.parse(text);
  } catch (err) {
    throw new Error(`invalid json: ${err}`);
  }
  if (!envelope || typeof envelope !== "object" || Array.isArray(envelope)) {
    throw new Error("envelope must be object");
  }
  if (envelope.v !== PROTOCOL_VERSION) {
    throw new Error(`unsupported protocol version: ${envelope.v}`);
  }
  if (typeof envelope.type !== "string" || !envelope.type) {
    throw new Error("missing type");
  }
  if (!envelope.payload || typeof envelope.payload !== "object" || Array.isArray(envelope.payload)) {
    throw new Error("payload must be object");
  }
  return { type: envelope.type, payload: envelope.payload };
}

export function encodeEvent(partial) {
  return encodeMessage(MSG_EVENT, {
    ts: partial.ts || new Date().toISOString(),
    type: partial.type,
    participant_id: partial.participant_id ?? null,
    participant_name: partial.participant_name ?? null,
    detail: partial.detail || {},
  });
}

export function encodePcmFrame({ participant_id, seq, sample_rate, pcm16_le }) {
  return encodeMessage(MSG_PCM_FRAME, {
    participant_id,
    seq,
    sample_rate,
    encoding: "pcm_s16le",
    data_b64: Buffer.from(pcm16_le).toString("base64"),
  });
}

export function encodeShutdown() {
  return encodeMessage(MSG_SHUTDOWN, {});
}

export function encodeControl(action, fields = {}) {
  if (typeof action !== "string" || !action) {
    throw new Error("control action must be non-empty string");
  }
  return encodeMessage(MSG_CONTROL, { action, ...fields });
}

export function decodeControlPayload(payload) {
  const action = payload?.action;
  if (typeof action !== "string" || !action) {
    throw new Error("control payload missing action");
  }
  const rest = { ...payload };
  delete rest.action;
  return { action, rest };
}

/** Chat message event helper (bridge → python). */
export function encodeChatMessageEvent({
  message_id,
  text,
  created_at,
  participant_id = null,
  participant_name = null,
  reply_to_id = null,
  is_private = null,
  ts = null,
  source = "sdk",
}) {
  const detail = {
    message_id,
    text,
    created_at,
    source,
  };
  if (reply_to_id != null) detail.reply_to_id = reply_to_id;
  if (is_private != null) detail.is_private = is_private;
  return encodeEvent({
    ts: ts || created_at,
    type: "chat_message",
    participant_id,
    participant_name,
    detail,
  });
}
