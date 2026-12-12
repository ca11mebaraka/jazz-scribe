/**
 * Shared PCM capturer: AudioWorklet (preferred) with ScriptProcessor fallback.
 * Issue #56 / task #31. Wire format unchanged (float→pcm16le@16k → b64).
 */
import { floatToPcm16, resampleFloat32, rmsFloat32 } from "../src/pcm_math.mjs";
import {
  PCM_CAPTURE_PROCESSOR_NAME,
  PCM_CAPTURE_WORKLET_SOURCE,
  PCM_FRAME_SAMPLES,
  normalizePcmCapturerMode,
  resolvePcmCapturerBackend,
} from "../src/pcm_worklet_core.mjs";

const TARGET_ASR_RATE = 16000;

/** @type {string|null} */
let sharedBlobUrl = null;
/** @type {WeakSet<object>} */
const modulesLoaded = typeof WeakSet !== "undefined" ? new WeakSet() : null;
let capturerRefCount = 0;

function b64FromInt16(int16) {
  const u8 = new Uint8Array(int16.buffer, int16.byteOffset, int16.byteLength);
  let s = "";
  const chunk = 0x8000;
  for (let i = 0; i < u8.length; i += chunk) {
    s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
  }
  return btoa(s);
}

function detectWorkletFeatures(ctx) {
  return {
    hasAudioWorkletNode: typeof AudioWorkletNode === "function",
    hasAudioWorklet: Boolean(ctx && ctx.audioWorklet),
  };
}

async function ensureWorkletModule(ctx) {
  if (modulesLoaded && modulesLoaded.has(ctx)) return;
  if (!sharedBlobUrl) {
    const blob = new Blob([PCM_CAPTURE_WORKLET_SOURCE], {
      type: "application/javascript",
    });
    sharedBlobUrl = URL.createObjectURL(blob);
  }
  await ctx.audioWorklet.addModule(sharedBlobUrl);
  if (modulesLoaded) modulesLoaded.add(ctx);
}

function retainWorkletBlob() {
  capturerRefCount += 1;
}

function releaseWorkletBlob() {
  capturerRefCount = Math.max(0, capturerRefCount - 1);
  if (capturerRefCount === 0 && sharedBlobUrl) {
    try {
      URL.revokeObjectURL(sharedBlobUrl);
    } catch (_) {}
    sharedBlobUrl = null;
  }
}

function emitPcmFromFloat(
  floatSamples,
  srcRate,
  participantId,
  onPcm,
  onStats,
  state,
) {
  if (!floatSamples || floatSamples.length === 0) return;
  if (!state.rateMismatchLogged && srcRate !== TARGET_ASR_RATE) {
    state.rateMismatchLogged = true;
    onStats?.({
      frames: 0,
      maxRms: 0,
      sampleRate: TARGET_ASR_RATE,
      ctxSampleRate: srcRate,
      rateMismatch: true,
      phase: "sample_rate_mismatch",
      ctxState: state.ctxState,
      trackInfo: state.trackInfo,
      capturerBackend: state.backend,
    });
  }
  const forAsr =
    srcRate === TARGET_ASR_RATE
      ? floatSamples
      : resampleFloat32(floatSamples, srcRate, TARGET_ASR_RATE);
  const rms = rmsFloat32(forAsr);
  if (rms > state.maxRms) state.maxRms = rms;
  state.frames += 1;
  state.receivedSamples += forAsr.length;
  if (state.frames === 1 || state.frames % 50 === 0) {
    onStats?.({
      frames: state.frames,
      maxRms: Number(state.maxRms.toFixed(5)),
      sampleRate: TARGET_ASR_RATE,
      ctxSampleRate: srcRate,
      ctxState: state.ctxState,
      trackInfo: state.trackInfo,
      capturerBackend: state.backend,
    });
  }
  onPcm(participantId, TARGET_ASR_RATE, b64FromInt16(floatToPcm16(forAsr)));
}

async function captureWithScriptProcessor(
  ctx,
  src,
  participantId,
  onPcm,
  onStats,
  state,
) {
  const processor = ctx.createScriptProcessor(PCM_FRAME_SAMPLES, 1, 1);
  processor.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    const srcRate = ctx.sampleRate || TARGET_ASR_RATE;
    state.ctxState = ctx.state;
    emitPcmFromFloat(input, srcRate, participantId, onPcm, onStats, state);
  };
  src.connect(processor);
  const gain = ctx.createGain();
  gain.gain.value = 0;
  processor.connect(gain);
  gain.connect(ctx.destination);
  return { processor, mute: gain, backend: "scriptprocessor" };
}

async function captureWithWorklet(
  ctx,
  src,
  participantId,
  onPcm,
  onStats,
  state,
) {
  await ensureWorkletModule(ctx);
  retainWorkletBlob();
  const node = new AudioWorkletNode(ctx, PCM_CAPTURE_PROCESSOR_NAME, {
    numberOfInputs: 1,
    numberOfOutputs: 1,
    outputChannelCount: [1],
    processorOptions: { frameSamples: PCM_FRAME_SAMPLES },
  });
  node.port.onmessage = (ev) => {
    const data = ev?.data;
    if (!data || data.type !== "pcm_frame" || !data.samples) return;
    const srcRate = ctx.sampleRate || TARGET_ASR_RATE;
    state.ctxState = ctx.state;
    emitPcmFromFloat(
      data.samples,
      srcRate,
      participantId,
      onPcm,
      onStats,
      state,
    );
  };
  src.connect(node);
  const gain = ctx.createGain();
  gain.gain.value = 0;
  node.connect(gain);
  gain.connect(ctx.destination);
  return {
    processor: node,
    mute: gain,
    backend: "worklet",
    _workletBlob: true,
    flush: () => {
      try {
        node.port.postMessage({ type: "flush" });
      } catch (_) {}
    },
  };
}

/**
 * Capture remote MediaStream PCM for ASR.
 *
 * @param {MediaStream} stream
 * @param {string} participantId
 * @param {(pid: string, sampleRate: number, pcmB64: string) => void} onPcm
 * @param {(stats: object) => void} [onStats]
 * @param {{
 *   mode?: string,
 *   onCapturerEvent?: (ev: object) => void,
 * }} [options]
 */
export async function capturePcm(
  stream,
  participantId,
  onPcm,
  onStats,
  options = {},
) {
  const tracks = stream.getAudioTracks();
  const trackInfo = tracks.map((t) => ({
    id: t.id,
    label: t.label,
    enabled: t.enabled,
    muted: t.muted,
    readyState: t.readyState,
  }));
  for (const t of tracks) {
    try {
      t.enabled = true;
    } catch (_) {}
  }

  const ctx = new AudioContext({ sampleRate: TARGET_ASR_RATE });
  if (ctx.state === "suspended") {
    try {
      await ctx.resume();
    } catch (_) {}
  }

  const audioEl = new Audio();
  audioEl.srcObject = stream;
  audioEl.autoplay = true;
  audioEl.volume = 0;
  audioEl.muted = false;
  try {
    await audioEl.play();
  } catch (_) {}

  let src;
  try {
    src = ctx.createMediaStreamSource(stream);
  } catch (e) {
    throw new Error(`createMediaStreamSource failed: ${String(e?.message || e)}`);
  }

  const mode = normalizePcmCapturerMode(options.mode);
  const features = detectWorkletFeatures(ctx);
  let decision = resolvePcmCapturerBackend(mode, features);
  const onCapturerEvent = options.onCapturerEvent;

  if (decision.hardFail) {
    try {
      await ctx.close();
    } catch (_) {}
    throw new Error(decision.error || "AudioWorklet required");
  }

  if (decision.warning) {
    onCapturerEvent?.({
      phase: "pcm_capturer_fallback",
      mode,
      backend: decision.backend,
      reason: decision.reason,
      warning: decision.warning,
    });
  }

  const state = {
    frames: 0,
    maxRms: 0,
    receivedSamples: 0,
    rateMismatchLogged: false,
    trackInfo,
    ctxState: ctx.state,
    backend: decision.backend,
    t0: Date.now(),
  };

  let graph;
  try {
    if (decision.backend === "worklet") {
      try {
        graph = await captureWithWorklet(
          ctx,
          src,
          participantId,
          onPcm,
          onStats,
          state,
        );
      } catch (err) {
        if (mode === "worklet") {
          throw err;
        }
        // auto: soft-fallback after addModule / node failure
        onCapturerEvent?.({
          phase: "pcm_capturer_fallback",
          mode,
          backend: "scriptprocessor",
          reason: "worklet_runtime_error",
          warning: String(err?.message || err).slice(0, 200),
        });
        decision = {
          backend: "scriptprocessor",
          hardFail: false,
          reason: "worklet_runtime_error",
        };
        state.backend = "scriptprocessor";
        graph = await captureWithScriptProcessor(
          ctx,
          src,
          participantId,
          onPcm,
          onStats,
          state,
        );
      }
    } else {
      graph = await captureWithScriptProcessor(
        ctx,
        src,
        participantId,
        onPcm,
        onStats,
        state,
      );
    }
  } catch (err) {
    try {
      await ctx.close();
    } catch (_) {}
    throw err;
  }

  onCapturerEvent?.({
    phase: "pcm_capturer_ready",
    mode,
    backend: graph.backend,
    reason: decision.reason,
    ctxSampleRate: ctx.sampleRate,
  });

  return {
    ctx,
    processor: graph.processor,
    mute: graph.mute,
    audioEl,
    backend: graph.backend,
    getFrames: () => state.frames,
    getMaxRms: () => state.maxRms,
    getReceivedSamples: () => state.receivedSamples,
    getCaptureStartedAt: () => state.t0,
    releaseExtras: () => {
      try {
        graph.flush?.();
      } catch (_) {}
      if (graph._workletBlob) releaseWorkletBlob();
    },
  };
}

export {
  normalizePcmCapturerMode,
  resolvePcmCapturerBackend,
  detectWorkletFeatures,
  TARGET_ASR_RATE,
};
