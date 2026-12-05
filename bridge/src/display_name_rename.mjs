/**
 * Live display-name rename for SaluteJazz.
 *
 * Public ``JazzRoom`` (SDK 26.x) has neither ``setUserName`` nor
 * ``updateParticipantName``. Rename lives on the internal room context
 * (ditox token ``JAZZ_ROOM_CONTEXT_TOKEN``) and on the Next ``$room``
 * API (``update-participant-name``), which is what roster/chat use.
 */
import { token } from "ditox";

/** Shareable with SDK via Symbol.for(key). */
export const JAZZ_ROOM_CONTEXT_TOKEN = token({
  key: "JAZZ_ROOM_CONTEXT_TOKEN",
});

export function readAtom(value) {
  if (value == null) {
    return undefined;
  }
  if (typeof value.get === "function") {
    try {
      return value.get();
    } catch {
      /* fall through */
    }
  }
  if (typeof value === "function") {
    try {
      return value();
    } catch {
      return undefined;
    }
  }
  return value;
}

export function localParticipantName(room) {
  const p = readAtom(room?.localParticipant);
  if (!p || typeof p !== "object") {
    return null;
  }
  const name = p.name ?? p.participantName ?? null;
  return name == null ? null : String(name);
}

export function readCanEditOwnName(room) {
  const perms = readAtom(room?.userPermissions);
  if (!perms || typeof perms !== "object") {
    return null;
  }
  return Boolean(perms.canEditOwnName);
}

export function resolveRoomContext(room) {
  try {
    if (!room?.container || typeof room.container.resolve !== "function") {
      return { ctx: null, nextRoom: null, error: "no_container" };
    }
    const ctx = room.container.resolve(JAZZ_ROOM_CONTEXT_TOKEN);
    if (!ctx) {
      return { ctx: null, nextRoom: null, error: "context_unresolved" };
    }
    const nextRoom = readAtom(ctx.$room) || readAtom(ctx.$nextRoom) || null;
    return { ctx, nextRoom, error: null };
  } catch (err) {
    return {
      ctx: null,
      nextRoom: null,
      error: String(err?.message || err).slice(0, 200),
    };
  }
}

/**
 * Attempt live rename. Returns a structured result for events.jsonl / console.
 *
 * @param {object} room JazzRoom from conferences.join
 * @param {string} name target display name
 * @param {{ delayMs?: number }} [opts]
 */
export async function applyDisplayName(room, name, opts = {}) {
  const next = String(name || "").trim();
  if (!next) {
    return { ok: false, reason: "empty_name", tried: [] };
  }
  const delayMs = Number(opts.delayMs ?? 150);
  const before = localParticipantName(room);
  const canEditOwnName = readCanEditOwnName(room);
  const tried = [];

  const { ctx, nextRoom, error: ctxError } = resolveRoomContext(room);
  if (ctxError) {
    tried.push({ via: "context", ok: false, reason: ctxError });
  }

  // Prefer server-side Next rename (roster + chat for other clients).
  if (nextRoom && typeof nextRoom.updateParticipantName === "function") {
    try {
      await nextRoom.updateParticipantName(next);
      tried.push({ via: "next.updateParticipantName", ok: true });
    } catch (err) {
      tried.push({
        via: "next.updateParticipantName",
        ok: false,
        reason: String(err?.message || err).slice(0, 200),
      });
    }
  } else if (!ctxError) {
    tried.push({
      via: "next.updateParticipantName",
      ok: false,
      reason: nextRoom ? "no_updateParticipantName" : "no_next_room",
    });
  }

  // Context setUserName → local conference nick (gated by canEditOwnName).
  if (ctx && typeof ctx.setUserName === "function") {
    if (canEditOwnName === false) {
      tried.push({
        via: "context.setUserName",
        ok: false,
        reason: "canEditOwnName_false",
      });
    } else {
      try {
        ctx.setUserName(next);
        tried.push({ via: "context.setUserName", ok: true });
      } catch (err) {
        tried.push({
          via: "context.setUserName",
          ok: false,
          reason: String(err?.message || err).slice(0, 200),
        });
      }
    }
  }

  // Future-proof: public room APIs if SDK exposes them later.
  if (typeof room?.updateParticipantName === "function") {
    try {
      await room.updateParticipantName(next);
      tried.push({ via: "room.updateParticipantName", ok: true });
    } catch (err) {
      tried.push({
        via: "room.updateParticipantName",
        ok: false,
        reason: String(err?.message || err).slice(0, 200),
      });
    }
  }
  if (typeof room?.setUserName === "function") {
    try {
      room.setUserName(next);
      tried.push({ via: "room.setUserName", ok: true });
    } catch (err) {
      tried.push({
        via: "room.setUserName",
        ok: false,
        reason: String(err?.message || err).slice(0, 200),
      });
    }
  }

  if (delayMs > 0) {
    await new Promise((resolve) => setTimeout(resolve, delayMs));
  }
  const after = localParticipantName(room);
  const anyOk = tried.some((t) => t.ok);
  const matched =
    typeof after === "string" &&
    (after === next ||
      after.includes(next) ||
      next.includes(after) ||
      // label swap (запись)→(пауза) without emoji still counts
      (next.includes("(пауза)") && after.includes("(пауза)")) ||
      (next.includes("(выход)") && after.includes("(выход)")));

  let reason;
  if (!tried.length) {
    reason = "no_rename_api";
  } else if (!anyOk) {
    reason = "all_paths_failed";
  } else if (!matched && after != null) {
    reason = "name_not_observed";
  }

  return {
    ok: anyOk,
    // Soft-ok when server accepted but local atom lagging.
    observed: matched,
    canEditOwnName,
    before,
    after,
    name: next.slice(0, 80),
    tried,
    reason,
  };
}
