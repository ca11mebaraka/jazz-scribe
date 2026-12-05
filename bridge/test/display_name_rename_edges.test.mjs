import test from "node:test";
import assert from "node:assert/strict";
import { createContainer } from "ditox";
import {
  JAZZ_ROOM_CONTEXT_TOKEN,
  applyDisplayName,
  localParticipantName,
  readAtom,
  readCanEditOwnName,
  resolveRoomContext,
} from "../src/display_name_rename.mjs";

test("readAtom falls through when get() throws and when callable throws", () => {
  const broken = {
    get() {
      throw new Error("boom");
    },
  };
  // get() throws → fall through to returning the object itself.
  assert.equal(readAtom(broken), broken);
  assert.equal(
    readAtom(() => {
      throw new Error("boom");
    }),
    undefined,
  );
  assert.equal(readAtom("plain"), "plain");
});

test("localParticipantName uses participantName fallback", () => {
  const room = {
    localParticipant: { get: () => ({ participantName: "Антон" }) },
  };
  assert.equal(localParticipantName(room), "Антон");
  assert.equal(localParticipantName({ localParticipant: { get: () => null } }), null);
  assert.equal(readCanEditOwnName({ userPermissions: { get: () => null } }), null);
});

test("resolveRoomContext covers no_container / unresolved / throw", () => {
  assert.equal(resolveRoomContext({}).error, "no_container");
  assert.equal(
    resolveRoomContext({ container: { resolve: () => null } }).error,
    "context_unresolved",
  );
  assert.match(
    resolveRoomContext({
      container: {
        resolve() {
          throw new Error("ditox-fail");
        },
      },
    }).error,
    /ditox-fail/,
  );
});

test("applyDisplayName empty name and no_rename paths", async () => {
  const empty = await applyDisplayName({ localParticipant: { get: () => ({ name: "x" }) } }, "  ", {
    delayMs: 0,
  });
  assert.equal(empty.ok, false);
  assert.equal(empty.reason, "empty_name");

  const noApi = await applyDisplayName(
    {
      localParticipant: { get: () => ({ name: "x" }) },
      userPermissions: { get: () => ({ canEditOwnName: true }) },
    },
    "y",
    { delayMs: 0 },
  );
  assert.equal(noApi.ok, false);
  assert.ok(noApi.tried.some((t) => t.via === "context" && t.reason === "no_container"));
});

test("applyDisplayName nextRoom missing updateParticipantName", async () => {
  const container = createContainer();
  container.bindValue(JAZZ_ROOM_CONTEXT_TOKEN, {
    $room: { get: () => ({}) },
  });
  const result = await applyDisplayName(
    {
      container,
      localParticipant: { get: () => ({ name: "a" }) },
      userPermissions: { get: () => ({ canEditOwnName: true }) },
    },
    "b",
    { delayMs: 0 },
  );
  assert.equal(result.ok, false);
  assert.ok(
    result.tried.some(
      (t) => t.via === "next.updateParticipantName" && t.reason === "no_updateParticipantName",
    ),
  );
});

test("applyDisplayName catches next/context/room rename failures", async () => {
  const local = { name: "was" };
  const container = createContainer();
  container.bindValue(JAZZ_ROOM_CONTEXT_TOKEN, {
    $room: {
      get: () => ({
        updateParticipantName: async () => {
          throw new Error("next-fail");
        },
      }),
    },
    setUserName() {
      throw new Error("ctx-fail");
    },
  });
  const room = {
    container,
    localParticipant: { get: () => local },
    userPermissions: { get: () => ({ canEditOwnName: true }) },
    updateParticipantName: async () => {
      throw new Error("room-upd-fail");
    },
    setUserName() {
      throw new Error("room-set-fail");
    },
  };
  const result = await applyDisplayName(room, "want", { delayMs: 0 });
  assert.equal(result.ok, false);
  assert.equal(result.reason, "all_paths_failed");
  assert.ok(result.tried.some((t) => /next-fail/.test(t.reason || "")));
  assert.ok(result.tried.some((t) => /ctx-fail/.test(t.reason || "")));
  assert.ok(result.tried.some((t) => /room-upd-fail/.test(t.reason || "")));
  assert.ok(result.tried.some((t) => /room-set-fail/.test(t.reason || "")));
});

test("applyDisplayName public room APIs + pause/exit label match + delay", async () => {
  const local = { name: "Протоколист (запись)" };
  const room = {
    localParticipant: { get: () => local },
    userPermissions: { get: () => ({ canEditOwnName: true }) },
    updateParticipantName: async (n) => {
      local.name = n.replace("⏸ ", "");
    },
    setUserName(n) {
      local.name = n.replace("⏹ ", "");
    },
  };
  const pause = await applyDisplayName(room, "⏸ Протоколист (пауза)", { delayMs: 5 });
  assert.equal(pause.ok, true);
  assert.equal(pause.observed, true);
  assert.ok(pause.after.includes("(пауза)"));

  const leave = await applyDisplayName(room, "⏹ Протоколист (выход)", { delayMs: 0 });
  assert.equal(leave.ok, true);
  assert.equal(leave.observed, true);
});

test("applyDisplayName soft-ok when name not observed after success", async () => {
  const local = { name: "old" };
  const container = createContainer();
  container.bindValue(JAZZ_ROOM_CONTEXT_TOKEN, {
    $room: {
      get: () => ({
        updateParticipantName: async () => {
          /* server ok but local atom stale */
        },
      }),
    },
  });
  const result = await applyDisplayName(
    {
      container,
      localParticipant: { get: () => local },
      userPermissions: { get: () => ({ canEditOwnName: true }) },
    },
    "new-name",
    { delayMs: 0 },
  );
  assert.equal(result.ok, true);
  assert.equal(result.observed, false);
  assert.equal(result.reason, "name_not_observed");
});
