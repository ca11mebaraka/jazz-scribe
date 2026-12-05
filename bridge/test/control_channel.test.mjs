import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { encodeControl, encodeMessage } from "../src/ipc.mjs";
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

test("control reader dispatches known action", async () => {
  const { serverSock, clientSock } = await pair();
  const seen = [];
  const reader = attachControlReader(serverSock, {
    onControl: (action, fields) => {
      seen.push({ action, fields });
    },
    log: () => {},
  });
  clientSock.write(encodeControl("chat_send", { text: "ping" }));
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(seen.length, 1);
  assert.equal(seen[0].action, "chat_send");
  assert.equal(seen[0].fields.text, "ping");
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("control reader ignores unknown action safely", async () => {
  const { serverSock, clientSock } = await pair();
  const unknown = [];
  const reader = attachControlReader(serverSock, {
    onControl: () => {
      throw new Error("should not run");
    },
    onUnknown: (info) => unknown.push(info),
    log: () => {},
  });
  clientSock.write(encodeControl("not_a_real_action", { x: 1 }));
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(unknown.length, 1);
  assert.equal(unknown[0].kind, "control_action");
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("control reader ignores non-control inbound types", async () => {
  const { serverSock, clientSock } = await pair();
  const unknown = [];
  const reader = attachControlReader(serverSock, {
    onUnknown: (info) => unknown.push(info),
    log: () => {},
  });
  clientSock.write(encodeMessage("event", { type: "meeting_started" }));
  await new Promise((r) => setTimeout(r, 80));
  assert.ok(unknown.some((u) => u.kind === "unexpected_type"));
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("control reader ignores unknown envelope type safely", async () => {
  const { serverSock, clientSock } = await pair();
  const unknown = [];
  const reader = attachControlReader(serverSock, {
    onControl: () => {
      throw new Error("should not run");
    },
    onUnknown: (info) => unknown.push(info),
    log: () => {},
  });
  clientSock.write(encodeMessage("future_type", { x: 1 }));
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(unknown.length, 1);
  assert.equal(unknown[0].kind, "message_type");
  assert.equal(unknown[0].value, "future_type");
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});
