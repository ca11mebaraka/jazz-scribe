import assert from "node:assert/strict";
import { test } from "node:test";
import {
  floatToPcm16,
  hasAudioEnergy,
  resampleFloat32,
  rmsFloat32,
} from "../src/pcm_math.mjs";

test("rmsFloat32 is ~0 for silence and >0 for a tone", () => {
  const silence = new Float32Array(1024);
  assert.equal(rmsFloat32(silence), 0);

  const tone = new Float32Array(1024);
  for (let i = 0; i < tone.length; i++) tone[i] = Math.sin((2 * Math.PI * 440 * i) / 16000);
  assert.ok(rmsFloat32(tone) > 0.1);
  assert.equal(hasAudioEnergy(tone), true);
  assert.equal(hasAudioEnergy(silence), false);
});

test("floatToPcm16 clamps and soft-limits overdrive", () => {
  const pcm = floatToPcm16(new Float32Array([0, 1, -1, 2, -2]));
  assert.equal(pcm[0], 0);
  assert.equal(pcm[1], 0x7fff);
  assert.equal(pcm[2], -0x8000);
  // |x|>1 uses tanh — below hard full-scale clip.
  assert.ok(pcm[3] < 0x7fff && pcm[3] > 30000);
  assert.ok(pcm[4] > -0x8000 && pcm[4] < -30000);
});

test("resampleFloat32 48k→16k keeps duration and energy", () => {
  const srcRate = 48000;
  const seconds = 0.05;
  const n = Math.round(srcRate * seconds);
  const tone = new Float32Array(n);
  for (let i = 0; i < n; i++) tone[i] = 0.3 * Math.sin((2 * Math.PI * 440 * i) / srcRate);
  const out = resampleFloat32(tone, srcRate, 16000);
  assert.ok(Math.abs(out.length / 16000 - seconds) < 0.005);
  assert.ok(rmsFloat32(out) > 0.05);
});

for (const srcRate of [8000, 16000, 24000, 44100, 48000]) {
  test(`resampleFloat32 ${srcRate}→16000 boundary`, () => {
    const seconds = 0.04;
    const n = Math.round(srcRate * seconds);
    const tone = new Float32Array(n);
    for (let i = 0; i < n; i++) tone[i] = 0.25 * Math.sin((2 * Math.PI * 330 * i) / srcRate);
    const out = resampleFloat32(tone, srcRate, 16000);
    assert.equal(srcRate === 16000 ? out.length : Math.round(n * (16000 / srcRate)), out.length);
    assert.ok(Math.abs(out.length / 16000 - seconds) < 0.01);
  });
}
