import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { connectTcpWithRetry, runSessionWithReconnect } from "../src/tcp_client.mjs";

async function reservePort() {
  const probe = net.createServer();
  const port = await new Promise((resolve, reject) => {
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => resolve(probe.address().port));
  });
  await new Promise((resolve) => probe.close(resolve));
  return port;
}

async function closeServer(server, sockets = []) {
  for (const sock of sockets) {
    try {
      sock.destroy();
    } catch {
      // ignore
    }
  }
  if (typeof server.closeAllConnections === "function") {
    server.closeAllConnections();
  }
  await new Promise((resolve) => server.close(resolve));
}

test("connectTcpWithRetry succeeds after initial refusals", async () => {
  const port = await reservePort();
  const sockets = [];
  const server = net.createServer((sock) => {
    sockets.push(sock);
    sock.end();
  });
  // Delay listen so the first client attempts get ECONNREFUSED, then succeed.
  const listenLater = setTimeout(() => {
    server.listen(port, "127.0.0.1");
  }, 300);

  let hits = 0;
  try {
    const socket = await connectTcpWithRetry("127.0.0.1", port, {
      attempts: 12,
      initialDelayMs: 80,
      maxDelayMs: 300,
      onAttempt: () => {
        hits += 1;
      },
    });
    assert.ok(socket);
    assert.ok(hits >= 1);
    socket.end();
  } finally {
    clearTimeout(listenLater);
    await closeServer(server, sockets);
  }
});

test("connectTcpWithRetry surfaces RU hint after exhausting attempts", async () => {
  const port = await reservePort();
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
  const port = await reservePort();
  const sockets = [];
  const server = net.createServer((sock) => {
    connects += 1;
    sockets.push(sock);
    sock.resume();
  });
  await new Promise((resolve) => server.listen(port, "127.0.0.1", resolve));

  let sessions = 0;
  try {
    await runSessionWithReconnect(
      "127.0.0.1",
      port,
      async (socket, meta) => {
        sessions += 1;
        try {
          if (meta.attempt === 1) {
            throw new Error("ingest socket closed mid-session");
          }
        } finally {
          socket.destroy();
        }
      },
      {
        attempts: 3,
        initialDelayMs: 10,
        maxDelayMs: 20,
        maxSessionRetries: 3,
      },
    );
    // Product contract: session callback runs again after a retryable error.
    // Accept-count can race on darwin (seen connects=1 with sessions=2).
    assert.equal(sessions, 2, `expected 2 sessions, got ${sessions}`);
    assert.ok(connects >= 1, `expected >=1 connect, got ${connects}`);
  } finally {
    // server.close() waits for open connections — destroy them or the test hangs on darwin.
    await closeServer(server, sockets);
  }
});
