import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { connectTcpWithRetry, runSessionWithReconnect } from "../src/tcp_client.mjs";

async function listenEphemeral(handler) {
  const server = net.createServer(handler);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  return { server, port };
}

test("connectTcpWithRetry succeeds after initial refusals", async () => {
  // Bind immediately on an ephemeral port, then close so early attempts refuse;
  // reopen after a short delay so retries succeed (avoids fixed-port races on CI).
  const { server, port } = await listenEphemeral((sock) => sock.end());
  await new Promise((resolve) => server.close(resolve));

  const reopen = setTimeout(() => {
    server.listen(port, "127.0.0.1");
  }, 250);

  let hits = 0;
  try {
    const socket = await connectTcpWithRetry("127.0.0.1", port, {
      attempts: 10,
      initialDelayMs: 100,
      maxDelayMs: 400,
      onAttempt: () => {
        hits += 1;
      },
    });
    assert.ok(socket);
    assert.ok(hits >= 1);
    socket.end();
  } finally {
    clearTimeout(reopen);
    await new Promise((resolve) => server.close(resolve));
  }
});

test("connectTcpWithRetry surfaces RU hint after exhausting attempts", async () => {
  const port = 18766;
  await assert.rejects(
    () =>
      connectTcpWithRetry("127.0.0.1", port, {
        attempts: 2,
        initialDelayMs: 20,
        maxDelayMs: 40,
      }),
    (err) => {
      const msg = String(err?.message || err);
      assert.match(msg, /ingest/i);
      assert.match(msg, /→/);
      assert.match(msg, /антивирус|localhost/i);
      return true;
    },
  );
});

test("runSessionWithReconnect retries after mid-session socket close", async () => {
  let connects = 0;
  const { server, port } = await listenEphemeral((sock) => {
    connects += 1;
    if (connects === 1) {
      // Drop first session mid-flight (slightly longer for macOS CI scheduling).
      setTimeout(() => sock.destroy(), 80);
      return;
    }
    sock.end();
  });

  let sessions = 0;
  try {
    await runSessionWithReconnect(
      "127.0.0.1",
      port,
      async (socket, meta) => {
        sessions += 1;
        if (meta.attempt === 1) {
          await new Promise((_, reject) => {
            socket.once("close", () => reject(new Error("ingest socket closed mid-session")));
            socket.once("error", (err) => reject(err));
          });
        }
        // Second attempt: clean exit.
      },
      {
        attempts: 4,
        initialDelayMs: 40,
        maxDelayMs: 80,
        maxSessionRetries: 3,
      },
    );
    assert.ok(sessions >= 2, `expected >=2 sessions, got ${sessions}`);
    assert.ok(connects >= 2, `expected >=2 connects, got ${connects}`);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});
