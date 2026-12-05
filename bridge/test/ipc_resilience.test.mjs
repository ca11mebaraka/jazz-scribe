import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { decodeMessage, encodeControl, encodeMessage } from "../src/ipc.mjs";
import { attachControlReader } from "../src/control_channel.mjs";

function pair() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      const clientSock = net.connect({ host: "127.0.0.1", port });
      server.once("connection", (serverSock) => {
        server.close();
        resolve({ serverSock, clientSock });
      });
      clientSock.once("error", reject);
    });
  });
}

test("decodeMessage rejects empty / broken JSON", () => {
  assert.throws(() => decodeMessage(""), /empty frame/);
  assert.throws(() => decodeMessage("   "), /empty frame/);
  assert.throws(() => decodeMessage("{not json"), /invalid json/);
  assert.throws(() => decodeMessage("null"), /envelope must be object/);
  assert.throws(() => decodeMessage("[]"), /envelope must be object/);
});

test("decodeMessage tolerates unknown payload fields", () => {
  const line = JSON.stringify({
    v: 1,
    type: "control",
    payload: { action: "ack", future_field: 42, nested: { x: 1 } },
  });
  const { type, payload } = decodeMessage(line);
  assert.equal(type, "control");
  assert.equal(payload.future_field, 42);
});

test("control reader ignores empty, broken, and huge frames", async () => {
  const { serverSock, clientSock } = await pair();
  const logs = [];
  const seen = [];
  const reader = attachControlReader(serverSock, {
    onControl: (action) => seen.push(action),
    log: (m) => logs.push(m),
  });

  clientSock.write("\n"); // empty
  clientSock.write("{broken\n");
  const huge = "x".repeat(256 * 1024);
  clientSock.write(
    JSON.stringify({ v: 1, type: "control", payload: { action: "ack", blob: huge } }) + "\n",
  );
  clientSock.write(encodeControl("ack", {}));
  // Unknown fields on a known action still dispatch.
  clientSock.write(
    encodeMessage("control", { action: "ack", unexpected: true, extra: [1, 2, 3] }),
  );

  await new Promise((r) => setTimeout(r, 120));
  assert.ok(logs.some((l) => /bad frame|empty|invalid json/i.test(l)));
  assert.ok(seen.includes("ack"));
  assert.ok(seen.length >= 2);
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});
