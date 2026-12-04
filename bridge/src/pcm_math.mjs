/** Shared PCM helpers (browser + Node tests). No secrets. */

export function rmsFloat32(input) {
  let sum = 0;
  const n = input.length;
  for (let i = 0; i < n; i++) sum += input[i] * input[i];
  return Math.sqrt(sum / Math.max(n, 1));
}

export function floatToPcm16(input) {
  const int16 = new Int16Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const s = Math.max(-1, Math.min(1, input[i]));
    int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return int16;
}

/** True when a float buffer looks like speech/energy rather than digital silence. */
export function hasAudioEnergy(input, threshold = 1e-4) {
  return rmsFloat32(input) >= threshold;
}
