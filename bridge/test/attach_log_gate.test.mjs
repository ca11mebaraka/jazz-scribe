/**
 * #254 P2 — poll hasStream:false log throttle.
 */

import assert from "node:assert/strict";
import test from "node:test";

import { shouldLogAttachAttempt } from "../src/attach_log_gate.mjs";

test("poll without stream: first fail logs, repeats suppressed", () => {
  const state = new Map();
  assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), true);
  assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), false);
  assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), false);
  // N cycles → still only the first logged; state stays false.
  for (let i = 0; i < 20; i += 1) {
    assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), false);
  }
});

test("poll true then false logs transition; non-poll always logs", () => {
  const state = new Map();
  assert.equal(shouldLogAttachAttempt(state, "p1", true, "poll"), true);
  assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), true);
  assert.equal(shouldLogAttachAttempt(state, "p1", false, "poll"), false);
  assert.equal(shouldLogAttachAttempt(state, "p2", false, "roster_sync"), true);
  assert.equal(shouldLogAttachAttempt(state, "p2", false, "roster_sync"), true);
});

test("per-pid independence", () => {
  const state = new Map();
  assert.equal(shouldLogAttachAttempt(state, "a", false, "poll"), true);
  assert.equal(shouldLogAttachAttempt(state, "b", false, "poll"), true);
  assert.equal(shouldLogAttachAttempt(state, "a", false, "poll"), false);
  assert.equal(shouldLogAttachAttempt(state, "b", false, "poll"), false);
});
