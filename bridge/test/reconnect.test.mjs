import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { connectTcpWithRetry } from "../src/tcp_client.mjs";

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
