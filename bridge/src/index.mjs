#!/usr/bin/env node
import { parseArgs } from "node:util";
import { runSessionWithReconnect, writeLine } from "./tcp_client.mjs";
import { encodeEvent } from "./ipc.mjs";
import { attachControlReader } from "./control_channel.mjs";
import { runMockSession } from "./mock_session.mjs";
import { liveConfigStatus, runSdkSession } from "./sdk_session.mjs";
import { installProcessGuards } from "./process_guards.mjs";

// Log stray rejections/exceptions; do not kill an active recording session.
installProcessGuards();

const { values } = parseArgs({
  options: {
    mock: { type: "boolean", default: false },
    host: { type: "string", default: "127.0.0.1" },
    port: { type: "string", default: "8765" },
    headed: { type: "boolean", default: false },
    "status-only": { type: "boolean", default: false },
    "connect-attempts": { type: "string", default: "8" },
    "session-retries": { type: "string", default: "5" },
  },
});

if (values["status-only"]) {
  const status = liveConfigStatus();
  // Never print secret values — only presence/length for JAZZ_SDK_KEY.
  console.log(JSON.stringify(status, null, 2));
  process.exit(0);
}

const port = Number(values.port);
const attempts = Math.max(1, Number(values["connect-attempts"] || 8));
const sessionRetries = Math.max(1, Number(values["session-retries"] || 5));

/** Shared mutable session hooks filled by mock/sdk runners in later PRs. */
const sessionHooks = {
  pcmCaptureEnabled: true,
  leaveRequested: false,
  onChatSend: null,
  onLeaveRoom: null,
  onSetPcmCapture: null,
  onSetDisplayName: null,
};

function emitReconnect(sock, i, extra = {}) {
  try {
    writeLine(
      sock,
      encodeEvent({
        type: "bridge_reconnected",
        detail: { attempt: i, ...extra },
      }),
    );
  } catch {
    // best-effort journal hint; session continues
  }
}

await runSessionWithReconnect(
  values.host,
  port,
  async (socket, meta) => {
    const controlReader = attachControlReader(socket, {
      onControl: async (action, fields) => {
        if (action === "set_pcm_capture") {
          sessionHooks.pcmCaptureEnabled = Boolean(fields.enabled);
          if (typeof sessionHooks.onSetPcmCapture === "function") {
            await sessionHooks.onSetPcmCapture(sessionHooks.pcmCaptureEnabled);
          }
          return;
        }
        if (action === "chat_send") {
          if (typeof sessionHooks.onChatSend === "function") {
            await sessionHooks.onChatSend(String(fields.text ?? ""));
          } else {
            console.error(
              `[control] chat_send (no handler yet): ${(fields.text || "").slice(0, 80)}`,
            );
          }
          return;
        }
        if (action === "leave_room") {
          sessionHooks.leaveRequested = true;
          if (typeof sessionHooks.onLeaveRoom === "function") {
            await sessionHooks.onLeaveRoom(Boolean(fields.end_conference));
          } else {
            console.error("[control] leave_room received (no handler yet)");
          }
          return;
        }
        if (action === "set_display_name") {
          const name = String(fields.name ?? "").trim();
          if (!name) {
            console.error("[control] set_display_name missing name");
            return;
          }
          if (typeof sessionHooks.onSetDisplayName === "function") {
            await sessionHooks.onSetDisplayName(name);
          } else {
            console.error(`[control] set_display_name (no handler yet): ${name.slice(0, 80)}`);
          }
          return;
        }
        if (action === "ack") {
          return;
        }
      },
    });

    // Surface mid-session socket death as a retryable error for the outer loop.
    const closed = new Promise((_, reject) => {
      socket.once("close", () => {
        if (!sessionHooks.leaveRequested) {
          reject(new Error("ingest socket closed mid-session"));
        }
      });
      socket.once("error", (err) => {
        reject(err || new Error("ingest socket error"));
      });
    });

    try {
      if (meta.resumed) {
        emitReconnect(socket, meta.attempt, { resumed: true, reason: "network_flap" });
      }
      const sessionPromise = values.mock
        ? runMockSession(socket, { sessionHooks })
        : runSdkSession(socket, { headless: !values.headed, sessionHooks });
      await Promise.race([sessionPromise, closed]);
    } finally {
      controlReader.close();
      try {
        socket.end();
      } catch {
        // already closed
      }
    }
  },
  {
    attempts,
    maxSessionRetries: sessionRetries,
    onAttempt: (i, n) => {
      if (i > 1) console.error(`ingest reconnect attempt ${i}/${n}`);
    },
    onReconnect: (sock, i) => emitReconnect(sock, i),
    shouldRetry: (err) => {
      if (sessionHooks.leaveRequested) return false;
      const msg = String(err?.message || err || "").toLowerCase();
      return (
        msg.includes("econn") ||
        msg.includes("socket") ||
        msg.includes("closed") ||
        msg.includes("reset") ||
        msg.includes("timed out") ||
        msg.includes("timeout") ||
        msg.includes("ingest")
      );
    },
  },
);
