#!/usr/bin/env node
import { parseArgs } from "node:util";
import { connectTcpWithRetry, writeLine } from "./tcp_client.mjs";
import { encodeEvent } from "./ipc.mjs";
import { runMockSession } from "./mock_session.mjs";
import { liveConfigStatus, runSdkSession } from "./sdk_session.mjs";

const { values } = parseArgs({
  options: {
    mock: { type: "boolean", default: false },
    host: { type: "string", default: "127.0.0.1" },
    port: { type: "string", default: "8765" },
    headed: { type: "boolean", default: false },
    "status-only": { type: "boolean", default: false },
    "connect-attempts": { type: "string", default: "8" },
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
const socket = await connectTcpWithRetry(values.host, port, {
  attempts,
  onAttempt: (i, n) => {
    if (i > 1) console.error(`ingest reconnect attempt ${i}/${n}`);
  },
  onReconnect: (sock, i) => {
    try {
      writeLine(
        sock,
        encodeEvent({
          type: "bridge_reconnected",
          detail: { attempt: i },
        }),
      );
    } catch {
      // best-effort journal hint; session continues
    }
  },
});
socket.setNoDelay(true);

try {
  if (values.mock) {
    await runMockSession(socket);
  } else {
    await runSdkSession(socket, { headless: !values.headed });
  }
} finally {
  socket.end();
}
