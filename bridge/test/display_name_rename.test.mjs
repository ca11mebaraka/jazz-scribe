import test from "node:test";
import assert from "node:assert/strict";
import { token } from "ditox";
import { createContainer } from "ditox";
import {
  JAZZ_ROOM_CONTEXT_TOKEN,
  applyDisplayName,
  localParticipantName,
  readAtom,
  readCanEditOwnName,
  resolveRoomContext,
} from "../src/display_name_rename.mjs";

test("JAZZ_ROOM_CONTEXT_TOKEN is Symbol.for shareable", () => {
  const other = token({ key: "JAZZ_ROOM_CONTEXT_TOKEN" });
  assert.equal(JAZZ_ROOM_CONTEXT_TOKEN.symbol, other.symbol);
});

test("readAtom supports get() and callable", () => {
  assert.equal(readAtom({ get: () => "x" }), "x");
  assert.equal(readAtom(() => "y"), "y");
  assert.equal(readAtom(null), undefined);
});

test("resolveRoomContext + applyDisplayName uses next.updateParticipantName", async () => {
  const calls = [];
  const local = { name: "Протоколист (запись)" };
  const nextRoom = {
    updateParticipantName: async (n) => {
      calls.push(n);
      local.name = n;
    },
  };
  const ctx = {
    $room: { get: () => nextRoom },
    setUserName: (n) => {
      calls.push(`ctx:${n}`);
      local.name = n;
    },
  };
  const container = createContainer();
  container.bindValue(JAZZ_ROOM_CONTEXT_TOKEN, ctx);
  const room = {
    container,
    localParticipant: { get: () => local },
    userPermissions: { get: () => ({ canEditOwnName: true }) },
  };

  assert.equal(localParticipantName(room), "Протоколист (запись)");
  assert.equal(readCanEditOwnName(room), true);
  const resolved = resolveRoomContext(room);
  assert.equal(resolved.nextRoom, nextRoom);

  const result = await applyDisplayName(room, "⏸ Протоколист (пауза)", {
    delayMs: 0,
  });
  assert.equal(result.ok, true);
  assert.equal(result.observed, true);
  assert.equal(result.after, "⏸ Протоколист (пауза)");
  assert.ok(calls.includes("⏸ Протоколист (пауза)"));
  assert.ok(result.tried.some((t) => t.via === "next.updateParticipantName" && t.ok));
  assert.ok(result.tried.some((t) => t.via === "context.setUserName" && t.ok));
});

test("applyDisplayName reports no_rename_api without container", async () => {
  const result = await applyDisplayName(
    {
      localParticipant: { get: () => ({ name: "x" }) },
      userPermissions: { get: () => ({ canEditOwnName: true }) },
    },
    "⏸ x",
    { delayMs: 0 },
  );
  assert.equal(result.ok, false);
  assert.equal(result.reason, "all_paths_failed");
});

test("canEditOwnName false still tries updateParticipantName", async () => {
  const calls = [];
  const local = { name: "a" };
  const nextRoom = {
    updateParticipantName: async (n) => {
      calls.push(n);
      local.name = n;
    },
  };
  const container = createContainer();
  container.bindValue(JAZZ_ROOM_CONTEXT_TOKEN, {
    $room: { get: () => nextRoom },
    setUserName: () => {
      throw new Error("should not run");
    },
  });
  const room = {
    container,
    localParticipant: { get: () => local },
    userPermissions: { get: () => ({ canEditOwnName: false }) },
  };
  const result = await applyDisplayName(room, "b", { delayMs: 0 });
  assert.equal(result.ok, true);
  assert.equal(calls[0], "b");
  assert.ok(
    result.tried.some(
      (t) => t.via === "context.setUserName" && t.reason === "canEditOwnName_false",
    ),
  );
});
