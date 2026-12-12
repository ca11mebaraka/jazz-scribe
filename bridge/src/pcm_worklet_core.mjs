/**
 * Pure helpers for PCM AudioWorklet capturer (issue #56 / task #31).
 * No DOM / AudioContext — unit-testable in Node.
 */

export const PCM_FRAME_SAMPLES = 4096;
export const PCM_CAPTURE_PROCESSOR_NAME = "pcm-capture";
export const DEFAULT_GAP_RATIO_THRESHOLD = 0.02;

/**
 * @param {unknown} raw
 * @returns {"auto"|"worklet"|"scriptprocessor"}
 */
export function normalizePcmCapturerMode(raw) {
  const v = String(raw == null ? "auto" : raw)
    .trim()
    .toLowerCase();
  if (v === "worklet" || v === "scriptprocessor" || v === "auto") return v;
  return "auto";
}

/**
 * @param {"auto"|"worklet"|"scriptprocessor"} mode
 * @param {{ hasAudioWorkletNode?: boolean, hasAudioWorklet?: boolean }} features
 * @returns {{
 *   backend: "worklet"|"scriptprocessor",
 *   hardFail: boolean,
 *   warning?: string,
 *   error?: string,
 *   reason: string,
 * }}
 */
export function resolvePcmCapturerBackend(mode, features = {}) {
  const normalized = normalizePcmCapturerMode(mode);
  const hasNode = Boolean(features.hasAudioWorkletNode);
  const hasWorklet = Boolean(features.hasAudioWorklet);
  const workletOk = hasNode && hasWorklet;

  if (normalized === "scriptprocessor") {
    return {
      backend: "scriptprocessor",
      hardFail: false,
      reason: "forced_scriptprocessor",
    };
  }

  if (normalized === "worklet") {
    if (workletOk) {
      return {
        backend: "worklet",
        hardFail: false,
        reason: "forced_worklet",
      };
    }
    return {
      backend: "worklet",
      hardFail: true,
      reason: "worklet_unavailable",
      error:
        "AudioWorklet unavailable but JAZZ_PCM_CAPTURER=worklet requires it",
    };
  }

  // auto
  if (workletOk) {
    return {
      backend: "worklet",
      hardFail: false,
      reason: "auto_worklet",
    };
  }
  return {
    backend: "scriptprocessor",
    hardFail: false,
    reason: "auto_fallback_scriptprocessor",
    warning:
      "AudioWorklet unavailable; falling back to ScriptProcessor (JAZZ_PCM_CAPTURER=auto)",
  };
}

/**
 * Ring buffer that emits full frames of `frameSamples` float32 samples.
 * @param {number} [frameSamples]
 */
export function createFloatRing(frameSamples = PCM_FRAME_SAMPLES) {
  const size = Math.max(1, Number(frameSamples) || PCM_FRAME_SAMPLES);
  let buf = new Float32Array(size);
  let filled = 0;

  return {
    push(chunk) {
      const out = [];
      if (!chunk || chunk.length === 0) return out;
      let offset = 0;
      while (offset < chunk.length) {
        const space = size - filled;
        const n = Math.min(space, chunk.length - offset);
        buf.set(chunk.subarray(offset, offset + n), filled);
        filled += n;
        offset += n;
        if (filled === size) {
          out.push(buf);
          buf = new Float32Array(size);
          filled = 0;
        }
      }
      return out;
    },
    flush() {
      if (filled === 0) return null;
      const rem = buf.subarray(0, filled);
      const copy = new Float32Array(rem.length);
      copy.set(rem);
      filled = 0;
      return copy;
    },
    get filled() {
      return filled;
    },
  };
}

/**
 * @param {number} receivedSamples
 * @param {number} expectedSamples
 * @returns {number} gap ratio in [0, 1]
 */
export function gapRatio(receivedSamples, expectedSamples) {
  const expected = Number(expectedSamples);
  if (!(expected > 0)) return 0;
  const received = Math.max(0, Number(receivedSamples) || 0);
  const r = 1 - received / expected;
  return r < 0 ? 0 : r;
}

/**
 * Build AudioWorkletProcessor source (Blob / addModule).
 * Ring accumulate lives inside the worklet; emits transferable Float32Array frames.
 *
 * @param {{ frameSamples?: number, processorName?: string }} [opts]
 * @returns {string}
 */
export function buildPcmCaptureWorkletSource(opts = {}) {
  const frameSamples = Number(opts.frameSamples) || PCM_FRAME_SAMPLES;
  const processorName = opts.processorName || PCM_CAPTURE_PROCESSOR_NAME;
  // Keep source self-contained: no imports (worklet isolate).
  return `
const FRAME_SAMPLES = ${frameSamples};
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const po = options && options.processorOptions ? options.processorOptions : {};
    this._frameSamples = Math.max(1, Number(po.frameSamples) || FRAME_SAMPLES);
    this._buf = new Float32Array(this._frameSamples);
    this._filled = 0;
    this.port.onmessage = (ev) => {
      if (!ev || !ev.data || ev.data.type !== "flush") return;
      if (this._filled <= 0) return;
      const rem = this._buf.slice(0, this._filled);
      this._filled = 0;
      this._buf = new Float32Array(this._frameSamples);
      this.port.postMessage({ type: "pcm_frame", samples: rem }, [rem.buffer]);
    };
  }
  process(inputs) {
    const ch = inputs && inputs[0] && inputs[0][0];
    if (!ch || ch.length === 0) return true;
    let offset = 0;
    while (offset < ch.length) {
      const space = this._frameSamples - this._filled;
      const n = Math.min(space, ch.length - offset);
      this._buf.set(ch.subarray(offset, offset + n), this._filled);
      this._filled += n;
      offset += n;
      if (this._filled === this._frameSamples) {
        const frame = this._buf;
        this.port.postMessage({ type: "pcm_frame", samples: frame }, [frame.buffer]);
        this._buf = new Float32Array(this._frameSamples);
        this._filled = 0;
      }
    }
    return true;
  }
}
registerProcessor(${JSON.stringify(processorName)}, PcmCaptureProcessor);
`.trim();
}

/** Default worklet source for production capturer. */
export const PCM_CAPTURE_WORKLET_SOURCE = buildPcmCaptureWorkletSource();
