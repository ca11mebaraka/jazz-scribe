import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { connectTcpWithRetry, runSessionWithReconnect } from "../src/tcp_client.mjs";

test("connectTcpWithRetry succeeds after initial refusals", async () => {
  const port = 18765;
  let hits = 0;
  const server = net.createServer((sock) => sock.end());
  // Start listening only after a couple of failed client attempts would fire —
  // instead: delay listen, client retries.
  const listenLater = setTimeout(() => {
    server.listen(port, "127.0.0.1");
  }, 400);

  const attempts = [];
  const socket = await connectTcpWithRetry("127.0.0.1", port, {
    attempts: 10,
    initialDelayMs: 100,
    maxDelayMs: 400,
    onAttempt: (i) => {
      hits += 1;
      attempts.push(i);
    },
  });
  assert.ok(socket);
  assert.ok(hits >= 1);
  socket.end();
  clearTimeout(listenLater);
  await new Promise((resolve) => server.close(resolve));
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
  const port = 18767;
  let connects = 0;
  const server = net.createServer((sock) => {
    connects += 1;
    if (connects === 1) {
      // Drop first session mid-flight.
      setTimeout(() => sock.destroy(), 30);
      return;
    }
    sock.end();
  });
  await new Promise((resolve) => server.listen(port, "127.0.0.1", resolve));

  let sessions = 0;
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
      initialDelayMs: 20,
      maxDelayMs: 40,
      maxSessionRetries: 3,
    },
  );
  assert.ok(sessions >= 2);
  assert.ok(connects >= 2);
  await new Promise((resolve) => server.close(resolve));
});
