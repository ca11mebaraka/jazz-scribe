/**
 * Browser-side SaluteJazz join + per-participant PCM capture.
 * Bundled to join_host.bundle.js (never logs secrets).
 */
import {
  createJazzWebSdk,
  createJazzClient,
  createSdkToken,
  handleEvent,
  USER_MEDIA_TYPE,
} from "@salutejs/jazz-sdk-web";

function b64FromInt16(int16) {
  const u8 = new Uint8Array(int16.buffer, int16.byteOffset, int16.byteLength);
  let s = "";
  const chunk = 0x8000;
  for (let i = 0; i < u8.length; i += chunk) {
    s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
  }
  return btoa(s);
}

function rmsFloat32(input) {
  let sum = 0;
  for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
  return Math.sqrt(sum / Math.max(input.length, 1));
}

async function capturePcm(stream, participantId, onPcm, onStats) {
  const tracks = stream.getAudioTracks();
  const trackInfo = tracks.map((t) => ({
    id: t.id,
    label: t.label,
    enabled: t.enabled,
    muted: t.muted,
    readyState: t.readyState,
  }));
  // Ensure tracks are enabled for capture.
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

  // Drive decoding via a muted HTMLAudioElement — more reliable for remote
  // WebRTC tracks in headless Chromium than MediaStreamSource alone.
  const audioEl = new Audio();
  audioEl.srcObject = stream;
  audioEl.autoplay = true;
  audioEl.muted = true;
  try {
    await audioEl.play();
  } catch (_) {
    // autoplay may still fail; MediaStreamSource path remains
  }

  let src;
  try {
    src = ctx.createMediaStreamSource(stream);
  } catch (e) {
    throw new Error(`createMediaStreamSource failed: ${String(e?.message || e)}`);
  }

  const processor = ctx.createScriptProcessor(4096, 1, 1);
  let frames = 0;
  let maxRms = 0;
  processor.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    const rms = rmsFloat32(input);
    if (rms > maxRms) maxRms = rms;
    frames += 1;
    if (frames === 1 || frames % 50 === 0) {
      onStats?.({
        frames,
        maxRms: Number(maxRms.toFixed(5)),
        sampleRate: ctx.sampleRate,
        ctxState: ctx.state,
        trackInfo,
      });
    }
    const int16 = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      const s = Math.max(-1, Math.min(1, input[i]));
      int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    onPcm(participantId, ctx.sampleRate, b64FromInt16(int16));
  };
  src.connect(processor);
  const mute = ctx.createGain();
  mute.gain.value = 0;
  processor.connect(mute);
  mute.connect(ctx.destination);
  return {
    ctx,
    processor,
    mute,
    audioEl,
    getFrames: () => frames,
    getMaxRms: () => maxRms,
  };
}

function participantSnapshot(p) {
  if (!p) return null;
  return {
    id: p.id,
    name: p.name,
    role: p.role,
    isGuest: p.isGuest,
    bot: p.bot || null,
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

function readAtom(value) {
  if (value == null) return undefined;
  // nrgy/SDK atoms may be callable or expose .get()
  if (typeof value === "function") {
    try {
      return value();
    } catch (_) {
      return undefined;
    }
  }
  if (typeof value.get === "function") {
    try {
      return value.get();
    } catch (_) {
      return undefined;
    }
  }
  return value;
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

window.__jazzScribeStart = async function jazzScribeStart(cfg) {
  const send = window.jazzScribeSend;
  const report = (event_type, extra = {}) =>
    send({ type: "event", event_type, ...extra });

  report("bridge_status", {
    detail: { phase: "sdk_init", serverUrlPresent: Boolean(cfg.serverUrl) },
  });

  const sdk = await createJazzWebSdk();
  const client = await createJazzClient(sdk, { serverUrl: cfg.serverUrl });

  report("bridge_status", { detail: { phase: "token" } });
  const tokenResult = await createSdkToken(cfg.sdkKey, {
    iss: cfg.iss || "jazz-scribe",
    userName: cfg.displayName,
    sub: cfg.userId || "jazz-scribe-bot",
  });
  const sdkToken =
    typeof tokenResult === "string"
      ? tokenResult
      : tokenResult.sdkToken || tokenResult.token;
  if (!sdkToken) {
    throw new Error("createSdkToken returned empty token");
  }
  await client.auth.loginBySdkToken(sdkToken);

  // Optional preflight: getDetails helps distinguish bad password vs join policy.
  if (typeof client.conferences.getDetails === "function") {
    try {
      report("bridge_status", { detail: { phase: "get_details" } });
      const details = await client.conferences.getDetails({
        roomId: cfg.conferenceId,
        conferenceId: cfg.conferenceId,
        password: cfg.password || "",
      });
      report("bridge_status", {
        detail: {
          phase: "get_details_ok",
          titlePresent: Boolean(details?.title || details?.roomTitle),
          lobbyEnabled:
            details?.lobbyEnabled ?? details?.settings?.lobbyEnabled ?? null,
        },
      });
    } catch (e) {
      report("bridge_status", {
        detail: {
          phase: "get_details_failed",
          name: e?.name || "Error",
          message: String(e?.message || e).slice(0, 300),
          code: e?.code || e?.error?.code || null,
        },
      });
    }
  }

  report("bridge_status", { detail: { phase: "join" } });
  const room = client.conferences.join({
    roomId: cfg.conferenceId,
    conferenceId: cfg.conferenceId,
    password: cfg.password || "",
  });

  const seenParticipants = new Set();
  const emitJoined = (p, extra = {}) => {
    if (!p?.id || seenParticipants.has(p.id)) return;
    seenParticipants.add(p.id);
    report("participant_joined", {
      participant_id: p.id,
      participant_name: p.name,
      detail: { ...participantSnapshot(p), ...extra },
    });
  };

  const unsubJoin = handleEvent(room.event$, "participantJoined", ({ payload }) => {
    emitJoined(payload.participant);
  });
  const unsubLeft = handleEvent(room.event$, "participantLeft", ({ payload }) => {
    const p = payload.participant;
    if (p?.id) seenParticipants.delete(p.id);
    report("participant_left", {
      participant_id: p.id,
      participant_name: p.name,
      detail: participantSnapshot(p),
    });
  });
  const unsubUpdate = handleEvent(
    room.event$,
    "participantUpdate",
    ({ payload }) => {
      const p = payload.participant || payload;
      report("participant_updated", {
        participant_id: p.id,
        participant_name: p.name,
        detail: participantSnapshot(p),
      });
    },
  );

  const capturers = new Map();

  const attachAudio = async (pid, stream, { local = false } = {}) => {
    if (!pid || capturers.has(pid)) return;
    // Bot does not need its own mic for ASR; local media source may not be a MediaStream.
    if (local) {
      report("bridge_status", {
        participant_id: pid,
        detail: { phase: "audio_track_skipped_local" },
      });
      return;
    }
    const okStream =
      typeof MediaStream !== "undefined" && stream instanceof MediaStream;
    report("bridge_status", {
      participant_id: pid,
      detail: {
        phase: "audio_track",
        hasStream: okStream,
        trackCount: okStream ? stream.getAudioTracks().length : 0,
        streamType: stream == null ? "null" : typeof stream,
      },
    });
    if (!okStream) return;
    try {
      const cap = await capturePcm(
        stream,
        pid,
        (participant_id, sample_rate, pcm_b64) => {
          send({ type: "pcm", participant_id, sample_rate, pcm_b64 });
        },
        (stats) => {
          report("bridge_status", {
            participant_id: pid,
            detail: { phase: "pcm_stats", ...stats },
          });
        },
      );
      capturers.set(pid, cap);
    } catch (e) {
      report("bridge_status", {
        participant_id: pid,
        detail: {
          phase: "audio_track_error",
          message: String(e?.message || e).slice(0, 200),
        },
      });
    }
  };

  const unsubTrack = handleEvent(room.event$, "addTrack", async ({ payload }) => {
    if (!isAudioMediaType(payload.mediaType)) return;
    await attachAudio(payload.participantId, payload.stream);
  });

  try {
    await room.ready("connected");
    report("bridge_status", { detail: { phase: "connected" } });

    // Sync roster already present in the room (join events may have been missed).
    const roster = listParticipants(room);
    report("bridge_status", {
      detail: { phase: "roster_sync", count: roster.length },
    });
    let local = null;
    try {
      local =
        typeof room.localParticipant?.get === "function"
          ? room.localParticipant.get()
          : null;
    } catch (_) {
      local = null;
    }
    const localId = local?.id;

    for (const p of roster) {
      if (!p?.id) continue;
      const isLocal = Boolean(localId && p.id === localId);
      emitJoined(p, { synced: true, local: isLocal });
      if (isLocal) {
        await attachAudio(p.id, null, { local: true });
        continue;
      }
      const existing = existingAudioStream(room, p.id);
      if (existing) await attachAudio(p.id, existing);
    }

    if (local && !roster.some((p) => p?.id === local.id)) {
      emitJoined(
        { ...local, name: local.name || cfg.displayName },
        { local: true },
      );
    } else if (!local && roster.length === 0) {
      emitJoined(
        { id: "local-bot", name: cfg.displayName },
        { bot: true, local: true, note: "localParticipant unavailable" },
      );
    }

    try {
      if (typeof room.muteAudioInput === "function") {
        await room.muteAudioInput(true);
      }
      if (typeof room.muteVideoInput === "function") {
        await room.muteVideoInput(true);
      }
    } catch (_) {
      // Bot may join without publishing media; mute is best-effort.
    }
  } catch (e) {
    let reason;
    try {
      reason = JSON.stringify(e?.reason ?? e?.error ?? null).slice(0, 300);
    } catch (_) {
      reason = e?.reason ? String(e.reason).slice(0, 200) : undefined;
    }
    report("bridge_status", {
      detail: {
        phase: "join_failed",
        name: e?.name || "Error",
        message: String(e?.message || e).slice(0, 400),
        reason,
      },
    });
    throw e;
  }

  window.__jazzScribeRoom = room;
  window.__jazzScribeCleanup = () => {
    try {
      unsubJoin();
    } catch (_) {}
    try {
      unsubLeft();
    } catch (_) {}
    try {
      unsubUpdate();
    } catch (_) {}
    try {
      unsubTrack();
    } catch (_) {}
    for (const [pid, c] of capturers.entries()) {
      report("bridge_status", {
        participant_id: pid,
        detail: {
          phase: "pcm_final",
          frames: c.getFrames?.() ?? null,
          maxRms: c.getMaxRms?.() ?? null,
        },
      });
      try {
        c.processor.disconnect();
      } catch (_) {}
      try {
        c.mute.disconnect();
      } catch (_) {}
      try {
        if (c.audioEl) {
          c.audioEl.pause();
          c.audioEl.srcObject = null;
        }
      } catch (_) {}
      try {
        c.ctx.close();
      } catch (_) {}
    }
    try {
      if (typeof room.leave === "function") room.leave();
      else if (typeof room.destroy === "function") room.destroy();
    } catch (_) {}
  };
  return { ok: true, capturerCount: capturers.size };
};
