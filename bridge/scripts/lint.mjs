#!/usr/bin/env node
/**
 * Lightweight bridge lint: syntax-check all src/test ESM modules via `node --check`.
 * No TypeScript project yet — this is the type/syntax gate for CI.
 */
import { readdir, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const targets = ["src", "test", "scripts"];

async function collectMjs(dir, out = []) {
  let entries;
  try {
    entries = await readdir(dir);
  } catch {
    return out;
  }
  for (const name of entries) {
    const full = path.join(dir, name);
    const st = await stat(full);
    if (st.isDirectory()) {
      await collectMjs(full, out);
    } else if (name.endsWith(".mjs")) {
      out.push(full);
    }
  }
  return out;
}

const files = [];
for (const t of targets) {
  await collectMjs(path.join(root, t), files);
}

let failed = 0;
for (const file of files.sort()) {
  const r = spawnSync(process.execPath, ["--check", file], { encoding: "utf8" });
  if (r.status !== 0) {
    failed += 1;
    console.error(`syntax error: ${path.relative(root, file)}`);
    if (r.stderr) console.error(r.stderr.trim());
  }
}

if (failed) {
  console.error(`lint failed: ${failed} file(s)`);
  process.exit(1);
}
console.log(`lint ok: ${files.length} modules`);
