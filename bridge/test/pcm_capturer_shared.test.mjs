/**
 * Equivalence: spike host and production capturer share worklet core (#56 / Q6).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import {
  PCM_CAPTURE_WORKLET_SOURCE,
  PCM_FRAME_SAMPLES,
  normalizePcmCapturerMode,
  resolvePcmCapturerBackend,
} from "../src/pcm_worklet_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const spikeSrc = readFileSync(
  path.join(__dirname, "../scripts/selftest_audio_spike_host.mjs"),
  "utf8",
);
const capturerSrc = readFileSync(
  path.join(__dirname, "../browser/pcm_capturer.mjs"),
  "utf8",
);

test("spike and pcm_capturer import shared pcm_worklet_core", () => {
  assert.match(spikeSrc, /from ["']\.\.\/src\/pcm_worklet_core\.mjs["']/);
  assert.match(capturerSrc, /from ["']\.\.\/src\/pcm_worklet_core\.mjs["']/);
  assert.match(spikeSrc, /PCM_CAPTURE_WORKLET_SOURCE/);
  assert.match(capturerSrc, /PCM_CAPTURE_WORKLET_SOURCE/);
});

test("shared worklet source is non-empty and frame-aligned", () => {
  assert.ok(PCM_CAPTURE_WORKLET_SOURCE.length > 100);
  assert.ok(PCM_FRAME_SAMPLES === 4096);
  assert.match(PCM_CAPTURE_WORKLET_SOURCE, /registerProcessor/);
});

test("mode resolve contract matches Q1 decisions", () => {
  assert.equal(normalizePcmCapturerMode("auto"), "auto");
  const autoOk = resolvePcmCapturerBackend("auto", {
    hasAudioWorkletNode: true,
    hasAudioWorklet: true,
  });
  assert.equal(autoOk.backend, "worklet");
  const autoFb = resolvePcmCapturerBackend("auto", {
    hasAudioWorkletNode: false,
    hasAudioWorklet: false,
  });
  assert.equal(autoFb.backend, "scriptprocessor");
  assert.ok(autoFb.warning);
  const forced = resolvePcmCapturerBackend("worklet", {
    hasAudioWorkletNode: false,
    hasAudioWorklet: false,
  });
  assert.equal(forced.hardFail, true);
});
