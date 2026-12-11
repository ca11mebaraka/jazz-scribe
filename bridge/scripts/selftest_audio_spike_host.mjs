/**
 * Spike #72 browser host: speaker publishes WebAudio MediaStreamDestination;
 * scribe captures remote PCM (maxRms). Bundled ESM for headless Chromium.
 */
import {
  createJazzWebSdk,
  createJazzClient,
  createSdkToken,
  handleEvent,
  USER_MEDIA_TYPE,
} from "@salutejs/jazz-sdk-web";
import {
  PCM_CAPTURE_PROCESSOR_NAME,
  PCM_CAPTURE_WORKLET_SOURCE,
  PCM_FRAME_SAMPLES,
  normalizePcmCapturerMode,
  resolvePcmCapturerBackend,
} from "../src/pcm_worklet_core.mjs";

function readAtom(v) {
  if (v == null) return undefined;
  if (typeof v === "function") {
    try {
      return v();
    } catch {
      return undefined;
    }
  }
  if (typeof v.get === "function") {
    try {
      return v.get();
    } catch {
      return undefined;
    }
  }
  return v;
}

function safeErr(e) {
  return {
    name: e?.name || "Error",
    message: String(e?.message || e).slice(0, 400),
    code: e?.code || e?.error?.code || null,
  };
}

function isAudioMediaType(mediaType) {
  return (
    mediaType === USER_MEDIA_TYPE.AUDIO ||
    mediaType === "audio" ||
    mediaType === "userAudio" ||
    mediaType === "AUDIO"
  );
}

function listParticipants(room) {
  try {
    if (typeof room.participants?.get === "function") {
      return room.participants.get() || [];
    }
  } catch (_) {}
  try {
    if (typeof room.remoteParticipants?.get === "function") {
      const remote = room.remoteParticipants.get() || [];
      const local =
        typeof room.localParticipant?.get === "function"
          ? room.localParticipant.get()
          : null;
      return local ? [local, ...remote] : remote;
    }
  } catch (_) {}
  return [];
}

function existingAudioStream(room, participantId) {
  try {
    if (typeof room.getAudioStream === "function") {
      const legacy = room.getAudioStream(participantId);
      if (legacy instanceof MediaStream) return legacy;
    }
  } catch (_) {}
  try {
    if (typeof room.getParticipantMediaSource === "function") {
      const src =
        room.getParticipantMediaSource(participantId, USER_MEDIA_TYPE.AUDIO) ||
        room.getParticipantMediaSource(participantId, "audio");
      const stream = readAtom(src?.stream);
      if (stream instanceof MediaStream) return stream;
    }
  } catch (_) {}
  return undefined;
}

async function loginClient(cfg) {
  const sdk = await createJazzWebSdk();
  const client = await createJazzClient(sdk, { serverUrl: cfg.serverUrl });
  const tokenResult = await createSdkToken(cfg.sdkKey, {
    iss: cfg.iss,
    userName: cfg.displayName,
    sub: cfg.sub,
  });
  const sdkToken =
    typeof tokenResult === "string"
      ? tokenResult
      : tokenResult.sdkToken || tokenResult.token;
  if (!sdkToken) throw new Error("empty sdk token");
  await client.auth.loginBySdkToken(sdkToken);
  return { sdk, client };
}

async function ensureRoom(client, cfg, out) {
  let conferenceId = cfg.conferenceId || "";
  let password = cfg.password || "";
  if (conferenceId) {
    return { conferenceId, password, created: false };
  }
  const createFn =
    client.conferences.createRoom || client.conferences.createConference;
  if (typeof createFn !== "function") {
    throw new Error(
      `no createRoom/createConference; keys=${Object.keys(client.conferences || {}).sort().join(",")}`,
    );
  }
  out.phases.push({ name: "createRoom", t: Date.now() });
  const created = await createFn.call(client.conferences, {
    title: "jazz-scribe-selftest-audio-spike",
    guestEnabled: true,
    lobbyEnabled: false,
  });
  conferenceId = created.roomId || created.id || "";
  password = created.password || "";
  out.phases.push({
    name: "createRoom_ok",
    t: Date.now(),
    idPresent: Boolean(conferenceId),
    passwordPresent: Boolean(password),
    roomType: created.roomType || null,
    responseKeys: Object.keys(created || {}).sort(),
  });
  return { conferenceId, password, created: true };
}

function participantBrief(p) {
  if (!p) return null;
  return {
    id: p.id || null,
    name: p.name || null,
    role: p.role || null,
    isGuest: p.isGuest ?? null,
  };
}

/**
 * Create synthetic tone MediaStream via WebAudio MediaStreamDestination.
 * Returns { stream, ctx, osc, localMaxRms, stop }.
 */
async function createToneStream({
  frequency = 440,
  sampleRate = 48000,
  gainValue = 0.25,
} = {}) {
  const ctx = new AudioContext({ sampleRate });
  if (ctx.state === "suspended") await ctx.resume();
  const osc = ctx.createOscillator();
  osc.frequency.value = frequency;
  const gain = ctx.createGain();
  gain.gain.value = gainValue;
  const dest = ctx.createMediaStreamDestination();
  osc.connect(gain);
  gain.connect(dest);
  osc.start();

  // Local energy probe on the same stream (diagnostics).
  let localMaxRms = 0;
  let localFrames = 0;
  const probeSrc = ctx.createMediaStreamSource(dest.stream);
  const processor = ctx.createScriptProcessor(4096, 1, 1);
  const silence = ctx.createGain();
  silence.gain.value = 0;
  processor.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    const rms = Math.sqrt(sum / Math.max(input.length, 1));
    if (rms > localMaxRms) localMaxRms = rms;
    localFrames += 1;
  };
  probeSrc.connect(processor);
  processor.connect(silence);
  silence.connect(ctx.destination);

  return {
    stream: dest.stream,
    ctx,
    sampleRate: ctx.sampleRate,
    getLocalMaxRms: () => localMaxRms,
    getLocalFrames: () => localFrames,
    stop: async () => {
      try {
        osc.stop();
      } catch (_) {}
      try {
        processor.disconnect();
      } catch (_) {}
      try {
        probeSrc.disconnect();
      } catch (_) {}
      try {
        await ctx.close();
      } catch (_) {}
    },
  };
}

function floatToWavBase64(floatChunks, sampleRate) {
  let total = 0;
  for (const c of floatChunks) total += c.length;
  const pcm = new Int16Array(total);
  let o = 0;
  for (const c of floatChunks) {
    for (let i = 0; i < c.length; i++) {
      const s = Math.max(-1, Math.min(1, c[i]));
      pcm[o++] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
  }
  const dataBytes = pcm.length * 2;
  const buf = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buf);
  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, dataBytes, true);
  new Int16Array(buf, 44).set(pcm);
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

async function captureRemotePcm(stream, onStats, options = {}) {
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

  const ctx = new AudioContext({ sampleRate: 16000 });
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

  const src = ctx.createMediaStreamSource(stream);
  let frames = 0;
  let maxRms = 0;
  let firstEnergyAt = null;
  const pcmChunks = [];
  const t0 = Date.now();

  const onFloat = (input) => {
    pcmChunks.push(new Float32Array(input));
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    const rms = Math.sqrt(sum / Math.max(input.length, 1));
    if (rms > maxRms) maxRms = rms;
    if (firstEnergyAt == null && rms > 0.01) firstEnergyAt = Date.now();
    frames += 1;
    if (frames === 1 || frames % 25 === 0) {
      onStats?.({
        frames,
        maxRms: Number(maxRms.toFixed(5)),
        firstEnergyMs: firstEnergyAt != null ? firstEnergyAt - t0 : null,
        sampleRate: ctx.sampleRate,
        ctxState: ctx.state,
        trackInfo,
        capturerBackend: backend,
      });
    }
  };

  const mode = normalizePcmCapturerMode(options.mode || "auto");
  const features = {
    hasAudioWorkletNode: typeof AudioWorkletNode === "function",
    hasAudioWorklet: Boolean(ctx.audioWorklet),
  };
  let decision = resolvePcmCapturerBackend(mode, features);
  if (decision.hardFail) {
    throw new Error(decision.error || "AudioWorklet required");
  }

  let processor;
  let backend = decision.backend;
  let workletBlobUrl = null;

  const connectScriptProcessor = () => {
    backend = "scriptprocessor";
    processor = ctx.createScriptProcessor(PCM_FRAME_SAMPLES, 1, 1);
    processor.onaudioprocess = (e) => {
      onFloat(e.inputBuffer.getChannelData(0));
    };
    src.connect(processor);
    const gain = ctx.createGain();
    gain.gain.value = 0;
    processor.connect(gain);
    gain.connect(ctx.destination);
    return gain;
  };

  let mute;
  if (decision.backend === "worklet") {
    try {
      const blob = new Blob([PCM_CAPTURE_WORKLET_SOURCE], {
        type: "application/javascript",
      });
      workletBlobUrl = URL.createObjectURL(blob);
      await ctx.audioWorklet.addModule(workletBlobUrl);
      processor = new AudioWorkletNode(ctx, PCM_CAPTURE_PROCESSOR_NAME, {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [1],
        processorOptions: { frameSamples: PCM_FRAME_SAMPLES },
      });
      processor.port.onmessage = (ev) => {
        const data = ev?.data;
        if (!data || data.type !== "pcm_frame" || !data.samples) return;
        onFloat(data.samples);
      };
      src.connect(processor);
      mute = ctx.createGain();
      mute.gain.value = 0;
      processor.connect(mute);
      mute.connect(ctx.destination);
      backend = "worklet";
    } catch (err) {
      if (mode === "worklet") throw err;
      if (workletBlobUrl) {
        try {
          URL.revokeObjectURL(workletBlobUrl);
        } catch (_) {}
        workletBlobUrl = null;
      }
      mute = connectScriptProcessor();
    }
  } else {
    mute = connectScriptProcessor();
  }

  return {
    getFrames: () => frames,
    getMaxRms: () => maxRms,
    getFirstEnergyAt: () => firstEnergyAt,
    getT0: () => t0,
    getBackend: () => backend,
    getWavBase64: () => floatToWavBase64(pcmChunks, ctx.sampleRate || 16000),
    getSampleCount: () => pcmChunks.reduce((n, c) => n + c.length, 0),
    stop: async () => {
      try {
        processor?.disconnect?.();
      } catch (_) {}
      try {
        mute?.disconnect?.();
      } catch (_) {}
      try {
        src.disconnect();
      } catch (_) {}
      try {
        audioEl.pause();
        audioEl.srcObject = null;
      } catch (_) {}
      if (workletBlobUrl) {
        try {
          URL.revokeObjectURL(workletBlobUrl);
        } catch (_) {}
      }
      try {
        await ctx.close();
      } catch (_) {}
    },
  };
}

/**
 * Path C playlist: decode WAV URLs → MediaStreamDestination → setUserAudioInput.
 */
async function createPlaylistStream(items) {
  const ctx = new AudioContext({ sampleRate: 48000 });
  if (ctx.state === "suspended") await ctx.resume();
  const dest = ctx.createMediaStreamDestination();
  const gain = ctx.createGain();
  gain.gain.value = 1.0;
  gain.connect(dest);

  let localMaxRms = 0;
  let localFrames = 0;
  const probeSrc = ctx.createMediaStreamSource(dest.stream);
  const processor = ctx.createScriptProcessor(4096, 1, 1);
  const silence = ctx.createGain();
  silence.gain.value = 0;
  processor.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    const rms = Math.sqrt(sum / Math.max(input.length, 1));
    if (rms > localMaxRms) localMaxRms = rms;
    localFrames += 1;
  };
  probeSrc.connect(processor);
  processor.connect(silence);
  silence.connect(ctx.destination);

  return {
    stream: dest.stream,
    sampleRate: ctx.sampleRate,
    getLocalMaxRms: () => localMaxRms,
    getLocalFrames: () => localFrames,
    play: async () => {
      const markers = [];
      const tPlayStart = Date.now();
      for (const item of items || []) {
        const res = await fetch(item.url);
        if (!res.ok) throw new Error(`fetch wav ${item.id}: ${res.status}`);
        const ab = await res.arrayBuffer();
        const audioBuf = await ctx.decodeAudioData(ab.slice(0));
        const src = ctx.createBufferSource();
        src.buffer = audioBuf;
        src.connect(gain);
        const t0 = Date.now();
        src.start();
        await new Promise((r) => {
          src.onended = () => r();
          // Fallback if onended misses.
          setTimeout(r, Math.ceil(audioBuf.duration * 1000) + 50);
        });
        const t1 = Date.now();
        markers.push({
          id: item.id,
          speaker: item.speaker || null,
          t0,
          t1,
          durationMs: t1 - t0,
          pauseMsAfter: item.pauseMsAfter || 0,
        });
        if (item.pauseMsAfter > 0) {
          await new Promise((r) => setTimeout(r, item.pauseMsAfter));
        }
      }
      return { markers, tPlayStart, tPlayEnd: Date.now() };
    },
    stop: async () => {
      try {
        processor.disconnect();
      } catch (_) {}
      try {
        probeSrc.disconnect();
      } catch (_) {}
      try {
        await ctx.close();
      } catch (_) {}
    },
  };
}

window.__selftestSpeakerRun = async function selftestSpeakerRun(cfg) {
  const out = {
    role: "speaker",
    phases: [],
    errors: [],
    room: null,
    participants: [],
    publish: null,
    api: {
      hasSetUserAudioInput: false,
      hasMuteAudioInput: false,
    },
  };
  const phase = (name, extra = {}) => {
    out.phases.push({ name, ...extra, t: Date.now() });
  };

  let room = null;
  let tone = null;
  try {
    phase("sdk_init");
    const { client } = await loginClient({
      serverUrl: cfg.serverUrl,
      sdkKey: cfg.sdkKey,
      displayName: cfg.displayName || "Спикер (самотест)",
      iss: "jazz-scribe-selftest-speaker",
      sub: "jazz-scribe-selftest-speaker",
    });
    phase("token_ok");

    const roomCreds = await ensureRoom(client, cfg, out);
    // Return credentials to orchestrator (never logged raw by runner scrub).
    out.room = {
      conferenceId: roomCreds.conferenceId,
      password: roomCreds.password,
      created: roomCreds.created,
    };
    // Mid-run bridge so Node can start scribe while speaker still publishes.
    window.__selftestRoomBridge = {
      conferenceId: roomCreds.conferenceId,
      password: roomCreds.password || "",
      created: roomCreds.created,
    };

    phase("join");
    room = client.conferences.join({
      roomId: roomCreds.conferenceId,
      conferenceId: roomCreds.conferenceId,
      password: roomCreds.password || "",
    });
    out.api.hasSetUserAudioInput = typeof room.setUserAudioInput === "function";
    out.api.hasMuteAudioInput = typeof room.muteAudioInput === "function";
    await room.ready();
    phase("joined", { status: readAtom(room.status) || null });

    const local = readAtom(room.localParticipant);
    out.localParticipant = participantBrief(local);

    const playlist = Array.isArray(cfg.playlist) ? cfg.playlist : null;
    if (playlist && playlist.length > 0) {
      tone = await createPlaylistStream(playlist);
      phase("playlist_ready", {
        sampleRate: tone.sampleRate,
        items: playlist.length,
        trackCount: tone.stream.getAudioTracks().length,
      });
    } else {
      tone = await createToneStream({
        frequency: cfg.frequency || 440,
        gainValue: cfg.gainValue ?? 0.35,
      });
      phase("tone_ready", {
        sampleRate: tone.sampleRate,
        trackCount: tone.stream.getAudioTracks().length,
        trackReady: tone.stream.getAudioTracks()[0]?.readyState || null,
      });
    }

    if (!out.api.hasSetUserAudioInput) {
      throw new Error("room.setUserAudioInput missing");
    }
    phase("setUserAudioInput");
    room.setUserAudioInput(tone.stream);
    if (out.api.hasMuteAudioInput) {
      phase("unmute");
      await room.muteAudioInput(false);
    }
    const mutedAfter = readAtom(room.isAudioInputMuted);
    phase("published", {
      isAudioInputMuted: mutedAfter ?? null,
      localMaxRmsEarly: Number(tone.getLocalMaxRms().toFixed(5)),
    });

    let tPlayStart;
    let tPlayEnd;
    let utteranceMarkers = null;
    if (playlist && playlist.length > 0 && typeof tone.play === "function") {
      // Let scribe attach remote capturer before first utterance.
      phase("pre_play_settle");
      await new Promise((r) => setTimeout(r, cfg.prePlaySettleMs || 8000));
      phase("playlist_play");
      const played = await tone.play();
      tPlayStart = played.tPlayStart;
      tPlayEnd = played.tPlayEnd;
      utteranceMarkers = played.markers;
    } else {
      const publishMs = cfg.publishMs || 12000;
      tPlayStart = Date.now();
      await new Promise((r) => setTimeout(r, publishMs));
      tPlayEnd = Date.now();
    }

    out.publish = {
      method: playlist?.length
        ? "MediaStreamDestination+playlist+setUserAudioInput"
        : "MediaStreamDestination+setUserAudioInput",
      frequency: playlist?.length ? null : cfg.frequency || 440,
      publishMs: tPlayEnd - tPlayStart,
      tPlayStart,
      tPlayEnd,
      localMaxRms: Number(tone.getLocalMaxRms().toFixed(5)),
      localFrames: tone.getLocalFrames(),
      isAudioInputMuted: readAtom(room.isAudioInputMuted) ?? null,
      utteranceMarkers,
    };

    out.participants = listParticipants(room).map(participantBrief);
    phase("publish_done", {
      localMaxRms: out.publish.localMaxRms,
      rosterSize: out.participants.length,
      utterances: utteranceMarkers?.length || 0,
    });

    out.ok = true;
  } catch (e) {
    out.ok = false;
    out.errors.push({ phase: "fatal", ...safeErr(e) });
  }
  window.__selftestSpeakerDone = true;

  out._cleanup = async ({ endConference = true } = {}) => {
    try {
      if (tone) await tone.stop();
    } catch (_) {}
    try {
      if (room && typeof room.setUserAudioInput === "function") {
        room.setUserAudioInput(undefined);
      }
    } catch (_) {}
    try {
      if (room && typeof room.leave === "function") {
        await room.leave({ endConference });
      }
    } catch (_) {}
  };
  // Stash for Node-driven leave (functions cannot cross evaluate boundary).
  window.__selftestSpeakerRoom = room;
  window.__selftestSpeakerTone = tone;
  window.__selftestSpeakerCleanup = out._cleanup;
  delete out._cleanup;
  return out;
};

window.__selftestSpeakerLeave = async function selftestSpeakerLeave(opts = {}) {
  const fn = window.__selftestSpeakerCleanup;
  if (typeof fn === "function") {
    await fn({ endConference: opts.endConference !== false });
    return { ok: true };
  }
  return { ok: false, note: "no cleanup" };
};

window.__selftestScribeRun = async function selftestScribeRun(cfg) {
  const out = {
    role: "scribe",
    phases: [],
    errors: [],
    participants: [],
    remote: [],
    echo: null,
  };
  const phase = (name, extra = {}) => {
    out.phases.push({ name, ...extra, t: Date.now() });
  };

  let room = null;
  const capturers = new Map();
  const statsLog = [];

  try {
    if (!cfg.conferenceId) throw new Error("scribe requires conferenceId");
    phase("sdk_init");
    const { client } = await loginClient({
      serverUrl: cfg.serverUrl,
      sdkKey: cfg.sdkKey,
      displayName: cfg.displayName || "Протоколист (запись)",
      iss: "jazz-scribe-selftest-scribe",
      sub: "jazz-scribe-selftest-scribe",
    });
    phase("token_ok");

    phase("join");
    room = client.conferences.join({
      roomId: cfg.conferenceId,
      conferenceId: cfg.conferenceId,
      password: cfg.password || "",
    });
    await room.ready();
    phase("joined", { status: readAtom(room.status) || null });

    const local = readAtom(room.localParticipant);
    const localId = local?.id || null;
    out.localParticipant = participantBrief(local);

    try {
      if (typeof room.muteAudioInput === "function") {
        await room.muteAudioInput(true);
      }
      if (typeof room.muteVideoInput === "function") {
        await room.muteVideoInput(true);
      }
      phase("local_muted");
    } catch (e) {
      out.errors.push({ phase: "mute_local", ...safeErr(e) });
    }

    const attach = async (pid, stream, source) => {
      if (!pid || capturers.has(pid)) return;
      if (localId && pid === localId) {
        phase("skip_local_track", { pid, source });
        return;
      }
      const ok =
        stream instanceof MediaStream && stream.getAudioTracks().length > 0;
      phase("track_candidate", {
        pid,
        source,
        ok,
        trackCount: ok ? stream.getAudioTracks().length : 0,
      });
      if (!ok) return;
      const cap = await captureRemotePcm(
        stream,
        (stats) => {
          statsLog.push({ pid, ...stats, t: Date.now() });
        },
        { mode: cfg.pcmCapturer || "auto" },
      );
      capturers.set(pid, { cap, source, attachedAt: Date.now() });
      phase("track_attached", {
        pid,
        source,
        capturerBackend: cap.getBackend?.() || null,
      });
    };

    const unsubTrack = handleEvent(room.event$, "addTrack", async ({ payload }) => {
      if (!isAudioMediaType(payload.mediaType)) return;
      await attach(payload.participantId, payload.stream, "addTrack");
    });
    const unsubTrackAlt = handleEvent(
      room.event$,
      "trackAdded",
      async ({ payload }) => {
        if (payload?.mediaType && !isAudioMediaType(payload.mediaType)) return;
        await attach(
          payload.participantId || payload.participant?.id,
          payload.stream,
          "trackAdded",
        );
      },
    );

    // Wait for speaker to appear + publish; poll existing streams.
    const waitMs = cfg.captureMs || 15000;
    const deadline = Date.now() + waitMs;
    while (Date.now() < deadline) {
      const roster = listParticipants(room);
      out.participants = roster.map(participantBrief);
      for (const p of roster) {
        if (!p?.id || (localId && p.id === localId)) continue;
        if (capturers.has(p.id)) continue;
        const existing = existingAudioStream(room, p.id);
        if (existing) await attach(p.id, existing, "poll");
      }
      if (capturers.size > 0) {
        // Keep capturing for remaining time so energy accumulates.
        await new Promise((r) =>
          setTimeout(r, Math.max(500, deadline - Date.now())),
        );
        break;
      }
      await new Promise((r) => setTimeout(r, 500));
    }

    out.remote = [...capturers.entries()].map(([pid, { cap, source, attachedAt }]) => ({
      participantId: pid,
      source,
      attachedAt,
      frames: cap.getFrames(),
      sampleCount: typeof cap.getSampleCount === "function" ? cap.getSampleCount() : null,
      maxRms: Number(cap.getMaxRms().toFixed(5)),
      firstEnergyAt: cap.getFirstEnergyAt(),
      captureT0: cap.getT0(),
      latencyToFirstEnergyMs:
        cap.getFirstEnergyAt() != null
          ? cap.getFirstEnergyAt() - cap.getT0()
          : null,
      wavBase64:
        typeof cap.getWavBase64 === "function" ? cap.getWavBase64() : null,
    }));
    out.statsSamples = statsLog.slice(-20);
    out.remoteEnergyOk = out.remote.some((r) => r.maxRms > 0.01);
    out.rosterHasSpeaker = out.participants.some(
      (p) =>
        p &&
        p.id !== localId &&
        /спикер|speaker/i.test(String(p.name || "")),
    );
    // Prefer the strongest remote track as the ASR capture.
    const best = [...out.remote].sort(
      (a, b) => (b.maxRms || 0) - (a.maxRms || 0),
    )[0];
    out.captureWavBase64 = best?.wavBase64 || null;
    out.captureSampleCount = best?.sampleCount || 0;

    // Echo heuristic: scribe must not publish; if local muted and we never
    // attach local, echo should be absent. Record local mute state.
    out.echo = {
      localAudioMuted: readAtom(room.isAudioInputMuted) ?? null,
      localCapturers: 0,
      note: "scribe does not publish; echo expected absent across contexts",
    };

    try {
      unsubTrack?.();
    } catch (_) {}
    try {
      unsubTrackAlt?.();
    } catch (_) {}

    for (const { cap } of capturers.values()) {
      try {
        await cap.stop();
      } catch (_) {}
    }

    out.ok = true;
  } catch (e) {
    out.ok = false;
    out.errors.push({ phase: "fatal", ...safeErr(e) });
  }

  window.__selftestScribeRoom = room;
  window.__selftestScribeCleanup = async ({ endConference = false } = {}) => {
    try {
      if (room && typeof room.leave === "function") {
        await room.leave({ endConference });
      }
    } catch (_) {}
  };
  return out;
};

window.__selftestScribeLeave = async function selftestScribeLeave(opts = {}) {
  const fn = window.__selftestScribeCleanup;
  if (typeof fn === "function") {
    await fn({ endConference: Boolean(opts.endConference) });
    return { ok: true };
  }
  return { ok: false, note: "no cleanup" };
};

window.__selftestAudioSpikeReady = true;
