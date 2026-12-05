import test from "node:test";
import assert from "node:assert/strict";
import { installProcessGuards } from "../src/process_guards.mjs";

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
