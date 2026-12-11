/**
 * Unit tests for AudioWorklet capturer pure helpers (no browser).
 * Issue #56 / task #31.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  PCM_FRAME_SAMPLES,
  normalizePcmCapturerMode,
  resolvePcmCapturerBackend,
  createFloatRing,
  gapRatio,
  buildPcmCaptureWorkletSource,
} from "../src/pcm_worklet_core.mjs";

test("normalizePcmCapturerMode defaults and aliases", () => {
  assert.equal(normalizePcmCapturerMode(undefined), "auto");
  assert.equal(normalizePcmCapturerMode(""), "auto");
  assert.equal(normalizePcmCapturerMode("AUTO"), "auto");
  assert.equal(normalizePcmCapturerMode("worklet"), "worklet");
  assert.equal(normalizePcmCapturerMode("scriptprocessor"), "scriptprocessor");
  assert.equal(normalizePcmCapturerMode("bogus"), "auto");
});

test("resolvePcmCapturerBackend: auto prefers worklet", () => {
  const r = resolvePcmCapturerBackend("auto", {
    hasAudioWorkletNode: true,
    hasAudioWorklet: true,
  });
  assert.equal(r.backend, "worklet");
  assert.equal(r.hardFail, false);
});

test("resolvePcmCapturerBackend: auto falls back to scriptprocessor with warning", () => {
  const r = resolvePcmCapturerBackend("auto", {
    hasAudioWorkletNode: false,
    hasAudioWorklet: false,
  });
  assert.equal(r.backend, "scriptprocessor");
  assert.equal(r.hardFail, false);
  assert.match(String(r.warning || ""), /fallback|ScriptProcessor|worklet/i);
});

test("resolvePcmCapturerBackend: worklet hard-fails when unavailable", () => {
  const r = resolvePcmCapturerBackend("worklet", {
    hasAudioWorkletNode: false,
    hasAudioWorklet: true,
  });
  assert.equal(r.backend, "worklet");
  assert.equal(r.hardFail, true);
  assert.match(String(r.error || ""), /AudioWorklet|unavailable|required/i);
});

test("resolvePcmCapturerBackend: scriptprocessor forced", () => {
  const r = resolvePcmCapturerBackend("scriptprocessor", {
    hasAudioWorkletNode: true,
    hasAudioWorklet: true,
  });
  assert.equal(r.backend, "scriptprocessor");
  assert.equal(r.hardFail, false);
});

test("createFloatRing accumulates quantum 128 into 4096 frames", () => {
  const ring = createFloatRing(PCM_FRAME_SAMPLES);
  const quantum = 128;
  const emitted = [];
  for (let q = 0; q < PCM_FRAME_SAMPLES / quantum; q++) {
    const chunk = new Float32Array(quantum);
    for (let i = 0; i < quantum; i++) chunk[i] = q + i / quantum;
    for (const frame of ring.push(chunk)) emitted.push(frame);
  }
  assert.equal(emitted.length, 1);
  assert.equal(emitted[0].length, PCM_FRAME_SAMPLES);
  assert.equal(emitted[0][0], 0);
  assert.equal(emitted[0][127], 127 / 128);
  assert.equal(emitted[0][128], 1);
});

test("createFloatRing keeps remainder and flush returns it", () => {
  const ring = createFloatRing(8);
  const a = ring.push(new Float32Array([1, 2, 3, 4, 5]));
  assert.equal(a.length, 0);
  const b = ring.push(new Float32Array([6, 7, 8, 9]));
  assert.equal(b.length, 1);
  assert.deepEqual([...b[0]], [1, 2, 3, 4, 5, 6, 7, 8]);
  const rem = ring.flush();
  assert.ok(rem);
  assert.deepEqual([...rem], [9]);
  assert.equal(ring.flush(), null);
});

test("gapRatio clamps and computes shortage", () => {
  assert.equal(gapRatio(100, 100), 0);
  assert.ok(Math.abs(gapRatio(98, 100) - 0.02) < 1e-12);
  assert.equal(gapRatio(110, 100), 0);
  assert.equal(gapRatio(0, 0), 0);
  assert.ok(gapRatio(0, 100) === 1);
});

test("gap_ratio threshold 0.02 holds for near-full 2s@16k", () => {
  const sampleRate = 16000;
  const seconds = 2;
  const expected = sampleRate * seconds;
  const received = Math.floor(expected * (1 - 0.019));
  assert.ok(gapRatio(received, expected) < 0.02);
  const tooGappy = Math.floor(expected * (1 - 0.03));
  assert.ok(gapRatio(tooGappy, expected) > 0.02);
});

test("buildPcmCaptureWorkletSource embeds processor name and frame size", () => {
  const src = buildPcmCaptureWorkletSource({
    frameSamples: 4096,
    processorName: "pcm-capture",
  });
  assert.match(src, /class\s+\w+\s+extends\s+AudioWorkletProcessor/);
  assert.match(src, /registerProcessor\(["']pcm-capture["']/);
  assert.match(src, /4096/);
  assert.match(src, /postMessage/);
  assert.match(src, /flush/);
});
