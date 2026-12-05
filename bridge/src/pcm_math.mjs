/** Shared PCM helpers (browser + Node tests). No secrets. */

export function rmsFloat32(input) {
  let sum = 0;
  const n = input.length;
  for (let i = 0; i < n; i++) sum += input[i] * input[i];
  return Math.sqrt(sum / Math.max(n, 1));
}

/**
 * Soft-limit overdrive then pack float32 → int16 (avoids hard-clip harshness).
 * Values already in [-1,1] stay linear; only |x|>1 goes through tanh.
 * @param {ArrayLike<number>} input
 * @returns {Int16Array}
 */
export function floatToPcm16(input) {
  const int16 = new Int16Array(input.length);
  for (let i = 0; i < input.length; i++) {
    let s = input[i];
    if (s > 1 || s < -1) s = Math.tanh(s);
    s = Math.max(-1, Math.min(1, s));
    int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return int16;
}

/**
 * Linear resample with simple anti-alias average when decimating (48k→16k).
 * Browser AudioContext often ignores the requested 16 kHz and stays at 48 kHz;
 * shipping PCM at the wrong rate was a live WER cliff for ASR.
 * @param {Float32Array|ArrayLike<number>} input
 * @param {number} srcRate
 * @param {number} dstRate
 * @returns {Float32Array}
 */
export function resampleFloat32(input, srcRate, dstRate) {
  const src = Number(srcRate) || 0;
  const dst = Number(dstRate) || 0;
  if (!input || !input.length || src <= 0 || dst <= 0) return new Float32Array(0);
  if (src === dst) return Float32Array.from(input);

  let floats = Float32Array.from(input);
  if (src > dst) {
    const win = Math.max(1, Math.round(src / dst));
    if (win > 1) {
      const smoothed = new Float32Array(floats.length);
      const half = Math.floor(win / 2);
      for (let i = 0; i < floats.length; i++) {
        const lo = Math.max(0, i - half);
        const hi = Math.min(floats.length, i + half + 1);
        let acc = 0;
        for (let j = lo; j < hi; j++) acc += floats[j];
        smoothed[i] = acc / (hi - lo);
      }
      floats = smoothed;
    }
  }

  const outN = Math.max(1, Math.round((floats.length * dst) / src));
  const out = new Float32Array(outN);
  if (outN === 1) {
    out[0] = floats[0] || 0;
    return out;
  }
  const scale = (floats.length - 1) / (outN - 1);
  for (let i = 0; i < outN; i++) {
    const pos = i * scale;
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, floats.length - 1);
    const frac = pos - i0;
    out[i] = floats[i0] * (1 - frac) + floats[i1] * frac;
  }
  return out;
}

/** True when a float buffer looks like speech/energy rather than digital silence. */
export function hasAudioEnergy(input, threshold = 1e-4) {
  return rmsFloat32(input) >= threshold;
}
