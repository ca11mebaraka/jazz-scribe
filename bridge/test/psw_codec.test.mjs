import assert from "node:assert/strict";
import { test } from "node:test";
import {
  decodeRoomPsw,
  encodeRoomPassword,
  looksLikeEncodedPsw,
  parseRoomUrl,
  resolveRoomPassword,
} from "../src/psw_codec.mjs";

const KNOWN = [
  ["pd499ooo", "OAMGUUtdChkGEwFHFEkdCgkZHA"],
  ["4p74kc9u", "OEcSUkYPBk8cVxVEGRsRXBNdCA"],
  ["9jt8314r", "OEoIEUpXVEIbWg8HFUNDURRQEg"],
];

test("encode/decode round-trip for known pairs", () => {
  for (const [raw, psw] of KNOWN) {
    assert.equal(encodeRoomPassword(raw), psw);
    assert.equal(decodeRoomPsw(psw), raw);
  }
});

test("looksLikeEncodedPsw distinguishes raw vs invite psw", () => {
  assert.equal(looksLikeEncodedPsw("pd499ooo"), false);
  assert.equal(looksLikeEncodedPsw("OAMGUUtdChkGEwFHFEkdCgkZHA"), true);
});

test("resolveRoomPassword accepts either form", () => {
  assert.equal(resolveRoomPassword("pd499ooo"), "pd499ooo");
  assert.equal(resolveRoomPassword("OAMGUUtdChkGEwFHFEkdCgkZHA"), "pd499ooo");
});

test("parseRoomUrl extracts id and raw password from /calls/ invite", () => {
  const parsed = parseRoomUrl(
    "https://salutejazz.ru/calls/tool-5g1c28?psw=OAMGUUtdChkGEwFHFEkdCgkZHA",
  );
  assert.equal(parsed.roomId, "tool-5g1c28");
  assert.equal(parsed.password, "pd499ooo");
  assert.equal(parsed.serverUrl, "https://salutejazz.ru");
});
