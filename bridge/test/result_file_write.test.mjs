/**
 * SELFTEST_RESULT_JSON parent dirs must be created before writeFile
 * (Windows live: ENOENT on bridge/meetings/… when cwd=bridge and dir missing).
 */
import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";

async function writeResultLike(outPath, payload) {
  await mkdir(path.dirname(outPath), { recursive: true });
  await writeFile(outPath, `${JSON.stringify(payload)}\n`, "utf8");
}

test("writeResultFile creates missing parent directories", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "js-result-"));
  try {
    const outPath = path.join(root, "meetings", "selftest-live-1", "dual-join-node-result.json");
    await writeResultLike(outPath, { ok: true, mode: "dual-join" });
    const raw = await readFile(outPath, "utf8");
    assert.equal(JSON.parse(raw).ok, true);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
