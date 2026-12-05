import test from "node:test";
import assert from "node:assert/strict";
import {
  installProcessGuards,
  scrubArgv,
  scrubSecretText,
} from "../src/process_guards.mjs";

test("unhandledRejection handler logs and does not exit", () => {
  const logs = [];
  const uninstall = installProcessGuards({ log: (m) => logs.push(m) });
  const handlers = process.listeners("unhandledRejection");
  assert.ok(handlers.length >= 1);
  handlers[handlers.length - 1](new Error("wave5-test-rejection"), Promise.resolve());
  assert.ok(logs.some((l) => l.includes("unhandledRejection")));
  assert.ok(logs.some((l) => l.includes("recording continues")));
  uninstall();
});

test("uncaughtException handler logs and does not exit", () => {
  const logs = [];
  const uninstall = installProcessGuards({ log: () => {} });
  // Re-install with fresh log after clean uninstall from previous patterns.
  uninstall();
  const logs2 = [];
  const uninstall2 = installProcessGuards({ log: (m) => logs2.push(m) });
  const handlers = process.listeners("uncaughtException");
  assert.ok(handlers.length >= 1);
  handlers[handlers.length - 1](new Error("wave5-test-exception"));
  assert.ok(logs2.some((l) => l.includes("uncaughtException")));
  assert.ok(logs2.some((l) => l.includes("recording continues")));
  uninstall2();
});

test("installProcessGuards is idempotent", () => {
  const a = installProcessGuards({ log: () => {} });
  const b = installProcessGuards({ log: () => {} });
  a();
  b();
});

test("scrubSecretText redacts env secrets and assignments", () => {
  const prev = process.env.JAZZ_ROOM_PASSWORD;
  process.env.JAZZ_ROOM_PASSWORD = "RoomPass99";
  try {
    const out = scrubSecretText("join failed password=RoomPass99");
    assert.equal(out.includes("RoomPass99"), false);
    assert.ok(out.includes("***"));
    assert.equal(scrubSecretText("https://x/?psw=abcDEF").includes("abcDEF"), false);
  } finally {
    if (prev === undefined) delete process.env.JAZZ_ROOM_PASSWORD;
    else process.env.JAZZ_ROOM_PASSWORD = prev;
  }
});

test("scrubArgv never echoes password tokens", () => {
  const out = scrubArgv(["node", "index.mjs", "--password", "secret", "--token=tok123"]);
  assert.deepEqual(out.slice(-3), ["--password", "***", "--token=***"]);
});

test("uncaughtException scrub removes password values", () => {
  const prev = process.env.JAZZ_ROOM_PASSWORD;
  process.env.JAZZ_ROOM_PASSWORD = "RoomPass99";
  const logs = [];
  const uninstall = installProcessGuards({ log: (m) => logs.push(m) });
  try {
    const handlers = process.listeners("uncaughtException");
    handlers[handlers.length - 1](new Error("password=RoomPass99"));
    assert.ok(logs.some((l) => l.includes("uncaughtException")));
    assert.ok(logs.every((l) => !l.includes("RoomPass99")));
  } finally {
    uninstall();
    if (prev === undefined) delete process.env.JAZZ_ROOM_PASSWORD;
    else process.env.JAZZ_ROOM_PASSWORD = prev;
  }
});
