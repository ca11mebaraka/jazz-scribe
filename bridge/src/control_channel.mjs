/**
 * Read python→bridge control frames from a duplex TCP socket.
 * Unknown message types / control actions are logged and ignored safely.
 */

import readline from "node:readline";
import {
  MSG_CONTROL,
  decodeMessage,
  decodeControlPayload,
  KNOWN_CONTROL_ACTIONS,
  KNOWN_MESSAGE_TYPES,
} from "./ipc.mjs";

/**
 * @param {import("node:net").Socket} socket
 * @param {{
 *   onControl?: (action: string, fields: Record<string, unknown>) => void | Promise<void>,
 *   onUnknown?: (info: { kind: string, value: string }) => void,
 *   log?: (msg: string) => void,
 * }} [handlers]
 * @returns {{ close: () => void }}
 */
export function attachControlReader(socket, handlers = {}) {
  const log = handlers.log || ((msg) => console.error(`[control] ${msg}`));
  const rl = readline.createInterface({ input: socket, crlfDelay: Infinity });

  const onLine = async (line) => {
    let decoded;
    try {
      decoded = decodeMessage(line);
    } catch (err) {
      log(`ignoring bad frame: ${err?.message || err}`);
      return;
    }
    const { type, payload } = decoded;
    if (!KNOWN_MESSAGE_TYPES.has(type)) {
      handlers.onUnknown?.({ kind: "message_type", value: type });
      log(`ignoring unknown message type: ${type}`);
      return;
    }
    if (type !== MSG_CONTROL) {
      // Bridge normally only receives control; ignore other types safely.
      handlers.onUnknown?.({ kind: "unexpected_type", value: type });
      log(`ignoring non-control inbound type: ${type}`);
      return;
    }
    let action;
    let rest;
    try {
      ({ action, rest } = decodeControlPayload(payload));
    } catch (err) {
      log(`ignoring bad control payload: ${err?.message || err}`);
      return;
    }
    if (!KNOWN_CONTROL_ACTIONS.has(action)) {
      handlers.onUnknown?.({ kind: "control_action", value: action });
      log(`ignoring unknown control action: ${action}`);
      return;
    }
    try {
      await handlers.onControl?.(action, rest);
    } catch (err) {
      log(`control handler error (${action}): ${err?.message || err}`);
    }
  };

  rl.on("line", (line) => {
    void onLine(line);
  });

  return {
    close() {
      rl.close();
    },
  };
}
