import assert from "node:assert/strict";
import { test } from "node:test";
import { floatToPcm16, hasAudioEnergy, rmsFloat32 } from "../src/pcm_math.mjs";

test("rmsFloat32 is ~0 for silence and >0 for a tone", () => {
  const silence = new Float32Array(1024);
  assert.equal(rmsFloat32(silence), 0);

  const tone = new Float32Array(1024);
  for (let i = 0; i < tone.length; i++) tone[i] = Math.sin((2 * Math.PI * 440 * i) / 16000);
  assert.ok(rmsFloat32(tone) > 0.1);
  assert.equal(hasAudioEnergy(tone), true);
  assert.equal(hasAudioEnergy(silence), false);
});

test("floatToPcm16 clamps and encodes signed 16-bit", () => {
  const pcm = floatToPcm16(new Float32Array([0, 1, -1, 2, -2]));
  assert.equal(pcm[0], 0);
  assert.equal(pcm[1], 0x7fff);
  assert.equal(pcm[2], -0x8000);
  assert.equal(pcm[3], 0x7fff);
  assert.equal(pcm[4], -0x8000);
});
