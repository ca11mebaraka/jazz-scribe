/**
 * SDK bot / locality flag mapping (#54) — no live conference, no secrets.
 */

import assert from "node:assert/strict";
import test from "node:test";

import {
  participantSnapshot,
  resolveSdkBot,
  resolveStableIdentity,
} from "../browser/participant_flags.mjs";

test("resolveSdkBot: null/undefined when SDK user has no bot field", () => {
  assert.equal(resolveSdkBot(null), null);
  assert.equal(resolveSdkBot(undefined), null);
  assert.equal(resolveSdkBot({ id: "u1", name: "Спикер (самотест)" }), null);
  assert.equal(resolveSdkBot({ id: "u1", bot: undefined }), null);
  assert.equal(resolveSdkBot({ id: "u1", bot: null }), null);
});

test("resolveSdkBot: public JazzRoomParticipantBot shape bot:{type}", () => {
  assert.deepEqual(resolveSdkBot({ id: "b1", bot: { type: "recorder" } }), {
    type: "recorder",
  });
  assert.deepEqual(resolveSdkBot({ id: "b1", bot: {} }), { type: "bot" });
});

test("resolveSdkBot: renamed/wire shapes type+botType", () => {
  assert.deepEqual(resolveSdkBot({ id: "b1", type: "bot", botType: "sip" }), {
    type: "sip",
  });
  assert.deepEqual(resolveSdkBot({ id: "b1", type: "bot" }), { type: "bot" });
  assert.deepEqual(resolveSdkBot({ id: "b1", botType: "legacy" }), {
    type: "legacy",
  });
});

test("participantSnapshot: local scribe with null SDK bot (createSdkToken path)", () => {
  const snap = participantSnapshot(
    { id: "local-1", name: "Протоколист (запись)", role: "member", isGuest: true },
    { local: true },
  );
  assert.equal(snap.bot, true);
  assert.equal(snap.sdkBot, null);
  assert.equal(snap.scribeLocal, true);
  assert.equal(snap.isLocal, true);
  assert.equal(snap.local, true);
  assert.equal(snap.name, "Протоколист (запись)");
});

test("participantSnapshot: remote speaker stays non-bot", () => {
  const snap = participantSnapshot(
    { id: "spk", name: "Спикер (самотест)", role: "member", isGuest: false },
    { local: false },
  );
  assert.equal(snap.bot, null);
  assert.equal(snap.sdkBot, null);
  assert.equal(snap.scribeLocal, false);
  assert.equal(snap.isLocal, false);
});

test("participantSnapshot: prefers real SDK bot flag when present", () => {
  const snap = participantSnapshot(
    {
      id: "sdk-bot",
      name: "VendorBot",
      role: "member",
      isGuest: false,
      bot: { type: "vendor" },
    },
    { local: false },
  );
  assert.equal(snap.bot, true);
  assert.deepEqual(snap.sdkBot, { type: "vendor" });
  assert.equal(snap.scribeLocal, false);
  assert.equal(snap.isLocal, false);
});

test("participantSnapshot: local + SDK bot keeps both marks", () => {
  const snap = participantSnapshot(
    { id: "local-bot", name: "Протоколист (запись)", bot: { type: "scribe" } },
    { local: true },
  );
  assert.equal(snap.bot, true);
  assert.deepEqual(snap.sdkBot, { type: "scribe" });
  assert.equal(snap.isLocal, true);
  assert.equal(snap.scribeLocal, true);
});

test("resolveStableIdentity: userId / nested user / missing", () => {
  assert.equal(resolveStableIdentity({ id: "s1", userId: "u-1" }), "u-1");
  assert.equal(resolveStableIdentity({ id: "s1", user: { id: "nested" } }), "nested");
  assert.equal(resolveStableIdentity({ id: "s1", name: "Guest" }), null);
});

test("participantSnapshot includes identity when SDK provides userId", () => {
  const snap = participantSnapshot(
    { id: "sess", name: "P1 Synthetic", userId: "stable-9", role: "member" },
    { local: false },
  );
  assert.equal(snap.identity, "stable-9");
  assert.equal(snap.userId, "stable-9");
});
