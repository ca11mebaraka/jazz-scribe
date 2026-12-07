/**
 * The room can end on the far side: the host closes the conference, or the SDK
 * destroys the room. Before this the bridge ignored all of it and sat on its
 * dwell timer for the full JAZZ_BRIDGE_DWELL_MS (15 min by default), so the
 * operator had to press Ctrl+C after every meeting.
 *
 * The decision logic lives in the browser bundle, which cannot run headlessly
 * without a real Chromium. To keep it covered we pin the two contracts the fix
 * depends on, and assert the source actually wires them — a copy of the logic in
 * the test would drift, a source assertion will not.
 */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const HOST_SRC = new URL("../browser/join_host.mjs", import.meta.url);
const SESSION_SRC = new URL("../src/sdk_session.mjs", import.meta.url);

const [host, session] = await Promise.all([
  readFile(HOST_SRC, "utf8"),
  readFile(SESSION_SRC, "utf8"),
]);

test("host subscribes to the events that mean the room is over", () => {
  for (const event of ["leave", "destroy", "disconnected"]) {
    assert.match(
      host,
      new RegExp(`handleEvent\\(room\\.event\\$, "${event}"`),
      `join_host.mjs must subscribe to "${event}"`,
    );
  }
});

test("only a remote end stops the session", () => {
  // Our own leave (localEnd) must not be treated as the conference closing:
  // the operator may leave on purpose and we still need the final PCM flush.
  const gate = host.match(/if \(reason === "(callEnd)"\)/);
  assert.ok(gate, "callEnd must be the condition for stopping");
  assert.doesNotMatch(
    host,
    /if \(reason === "localEnd"\)\s*\{[^}]*markRoomEnded/,
    "localEnd must not end the session",
  );
});

test("stopping is idempotent and reports once", () => {
  // leave + destroy often arrive together; a second report would duplicate
  // meeting_ended in the transcript.
  assert.match(host, /if \(roomEnded\) return;/, "markRoomEnded must be guarded");
});

test("host tells the session to stop", () => {
  assert.match(host, /send\(\{ type: "leave_requested", reason \}\)/);
  assert.match(
    session,
    /message\?\.type === "leave_requested"/,
    "sdk_session must handle leave_requested",
  );
  assert.match(
    session,
    /sessionHooks\.leaveRequested = true/,
    "leave_requested must flip the flag the dwell race polls",
  );
});

test("room_ended is an event the store accepts", () => {
  assert.match(session, /"room_ended",/, "room_ended must be in the known set");
});

test("subscriptions are torn down, room_end ones included", () => {
  for (const unsub of ["unsubLeave", "unsubDestroy", "unsubDisconnected"]) {
    assert.match(host, new RegExp(`${unsub}\\(\\)`), `${unsub} must be called`);
  }
});

test("dwell timer remains the fallback", () => {
  // The room-end path must not remove the timer: a bridge that joins a room
  // nobody ends still needs to stop eventually.
  assert.match(session, /JAZZ_BRIDGE_DWELL_MS \|\| 900_000/);
  assert.match(session, /page\.waitForTimeout\(dwellMs\)/);
});
