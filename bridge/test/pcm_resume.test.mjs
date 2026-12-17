/**
 * #254 P0 — __jazzScribeResumePcm is exported from join_host source.
 * Full browser smoke is covered elsewhere; here we only assert the hook exists
 * in the module text (no live conference).
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const joinHost = path.join(__dirname, "../browser/join_host.mjs");

test("join_host defines __jazzScribeResumePcm for silence recovery", () => {
  const src = fs.readFileSync(joinHost, "utf8");
  assert.match(src, /__jazzScribeResumePcm\s*=\s*async/);
  assert.match(src, /pcm_silence_resume/);
  assert.match(src, /phase:\s*"pcm_resume"/);
});
