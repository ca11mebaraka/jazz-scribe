#!/usr/bin/env node
import { parseArgs } from "node:util";
import { connectTcp } from "./tcp_client.mjs";
import { runMockSession } from "./mock_session.mjs";
import { liveConfigStatus, runSdkSession } from "./sdk_session.mjs";

const { values } = parseArgs({
  options: {
    mock: { type: "boolean", default: false },
    host: { type: "string", default: "127.0.0.1" },
    port: { type: "string", default: "8765" },
    headed: { type: "boolean", default: false },
    "status-only": { type: "boolean", default: false },
  },
});

if (values["status-only"]) {
  const status = liveConfigStatus();
  // Never print secret values — only presence/length for JAZZ_SDK_KEY.
  console.log(JSON.stringify(status, null, 2));
  process.exit(0);
}

const port = Number(values.port);
const socket = await connectTcp(values.host, port);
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
