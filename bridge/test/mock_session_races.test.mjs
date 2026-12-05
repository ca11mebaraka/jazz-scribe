import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { decodeMessage, encodeControl } from "../src/ipc.mjs";
import { attachControlReader } from "../src/control_channel.mjs";
import { runMockSession } from "../src/mock_session.mjs";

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

function attachLineCollector(sock) {
  const collected = [];
  let buf = "";
  const onData = (chunk) => {
    buf += chunk.toString("utf8");
    let idx;
    while ((idx = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, idx);
      buf = buf.slice(idx + 1);
      if (!line.trim()) continue;
      try {
        collected.push(decodeMessage(line));
      } catch {
        // partial/corrupt during teardown — ignore
      }
    }
  };
  sock.on("data", onData);
  return {
    collected,
    close() {
      sock.off("data", onData);
    },
  };
}

function makeHooks() {
  return {
    pcmCaptureEnabled: true,
    leaveRequested: false,
    onChatSend: null,
    onLeaveRoom: null,
    onSetPcmCapture: null,
    onSetDisplayName: null,
  };
}

test("mock cycle: join → pcm → chat → leave", async () => {
  const { serverSock, clientSock } = await pair();
  const hooks = makeHooks();
  const reader = attachControlReader(serverSock, {
    onControl: async (action, fields) => {
      if (action === "leave_room") {
        hooks.leaveRequested = true;
        await hooks.onLeaveRoom?.(Boolean(fields.end_conference));
      }
      if (action === "chat_send") {
        await hooks.onChatSend?.(String(fields.text ?? ""));
      }
    },
    log: () => {},
  });

  const session = runMockSession(serverSock, { sessionHooks: hooks, dwellMs: 250 });
  await new Promise((r) => setTimeout(r, 30));
  clientSock.write(encodeControl("chat_send", { text: "/scribe status" }));
  await new Promise((r) => setTimeout(r, 30));
  clientSock.write(encodeControl("leave_room", { end_conference: false }));
  await new Promise((r) => setTimeout(r, 40));
  assert.equal(hooks.leaveRequested, true);
  await session;
  reader.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("leave_before_join aborts without participant_joined", async () => {
  const { serverSock, clientSock } = await pair();
  const hooks = makeHooks();
  hooks.leaveRequested = true;
  const col = attachLineCollector(clientSock);
  await runMockSession(serverSock, {
    sessionHooks: hooks,
    scenario: "leave_before_join",
    dwellMs: 50,
  });
  await new Promise((r) => setTimeout(r, 30));
  const types = col.collected.map((m) =>
    m.type === "event" ? m.payload.type : m.type,
  );
  assert.ok(types.includes("meeting_ended"));
  assert.ok(types.includes("shutdown"));
  assert.equal(types.includes("participant_joined"), false);
  assert.equal(types.includes("pcm_frame"), false);
  col.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("double_leave emits meeting_ended once", async () => {
  const { serverSock, clientSock } = await pair();
  const hooks = makeHooks();
  const col = attachLineCollector(clientSock);
  await runMockSession(serverSock, {
    sessionHooks: hooks,
    scenario: "double_leave",
    dwellMs: 50,
  });
  await new Promise((r) => setTimeout(r, 30));
  const ended = col.collected.filter(
    (m) => m.type === "event" && m.payload.type === "meeting_ended",
  );
  const shutdowns = col.collected.filter((m) => m.type === "shutdown");
  assert.equal(ended.length, 1);
  assert.equal(shutdowns.length, 1);
  assert.equal(hooks.leaveRequested, true);
  col.close();
  serverSock.destroy();
  clientSock.destroy();
});

test("same_name_join keeps two participant ids", async () => {
  const { serverSock, clientSock } = await pair();
  const hooks = makeHooks();
  const col = attachLineCollector(clientSock);
  await runMockSession(serverSock, {
    sessionHooks: hooks,
    scenario: "same_name_join",
    dwellMs: 50,
  });
  await new Promise((r) => setTimeout(r, 30));
  const joins = col.collected.filter(
    (m) => m.type === "event" && m.payload.type === "participant_joined",
  );
  assert.equal(joins.length, 2);
  const ids = joins.map((j) => j.payload.participant_id).sort();
  const names = joins.map((j) => j.payload.participant_name);
  assert.deepEqual(ids, ["alice-a", "alice-b"]);
  assert.ok(names.every((n) => n === "Алиса"));
  col.close();
  serverSock.destroy();
  clientSock.destroy();
});
