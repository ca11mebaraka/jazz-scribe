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
  withAnonymousJoin,
} from "@salutejs/jazz-sdk-web";
import { chatPlugin, getChatService } from "@salutejs/jazz-sdk-web-plugins";
import { applyDisplayName } from "../src/display_name_rename.mjs";
import { floatToPcm16, resampleFloat32, rmsFloat32 } from "../src/pcm_math.mjs";

const TARGET_ASR_RATE = 16000;

function b64FromInt16(int16) {
  const u8 = new Uint8Array(int16.buffer, int16.byteOffset, int16.byteLength);
  let s = "";
  const chunk = 0x8000;
  for (let i = 0; i < u8.length; i += chunk) {
    s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
  }
  return btoa(s);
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
  // Chromium/WebRTC often ignores the requested rate and stays at 48 kHz.
  let rateMismatchLogged = false;

  // Keep a playing HTMLAudioElement attached so Chromium continues decoding
  // remote WebRTC audio into the MediaStream (volume 0 — no local speakers).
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

  const processor = ctx.createScriptProcessor(4096, 1, 1);
  let frames = 0;
  let maxRms = 0;
  processor.onaudioprocess = (e) => {
    const input = e.inputBuffer.getChannelData(0);
    // Chromium often keeps hardware rate (48 kHz) despite AudioContext({16000}).
    const srcRate = ctx.sampleRate || TARGET_ASR_RATE;
    if (!rateMismatchLogged && srcRate !== TARGET_ASR_RATE) {
      rateMismatchLogged = true;
      onStats?.({
        frames: 0,
        maxRms: 0,
        sampleRate: TARGET_ASR_RATE,
        ctxSampleRate: srcRate,
        rateMismatch: true,
        phase: "sample_rate_mismatch",
        ctxState: ctx.state,
        trackInfo,
      });
    }
    const forAsr =
      srcRate === TARGET_ASR_RATE
        ? input
        : resampleFloat32(input, srcRate, TARGET_ASR_RATE);
    const rms = rmsFloat32(forAsr);
    if (rms > maxRms) maxRms = rms;
    frames += 1;
    if (frames === 1 || frames % 50 === 0) {
      onStats?.({
        frames,
        maxRms: Number(maxRms.toFixed(5)),
        sampleRate: TARGET_ASR_RATE,
        ctxSampleRate: srcRate,
        ctxState: ctx.state,
        trackInfo,
      });
    }
    onPcm(participantId, TARGET_ASR_RATE, b64FromInt16(floatToPcm16(forAsr)));
  };
  src.connect(processor);
  const gain = ctx.createGain();
  gain.gain.value = 0;
  processor.connect(gain);
  gain.connect(ctx.destination);
  return {
    ctx,
    processor,
    mute: gain,
    audioEl,
    getFrames: () => frames,
    getMaxRms: () => maxRms,
  };
}

function participantSnapshot(p, extra = {}) {
  if (!p) return null;
  // Web SDK createSdkToken has no JazzRoomParticipantBot flag; sdkBot stays null.
  // For the local scribe we mark bot=true ourselves (disclosure still via display name).
  const sdkBot = p.bot ?? null;
  const markedBot = extra.local === true ? true : sdkBot;
  return {
    id: p.id,
    name: p.name,
    role: p.role,
    isGuest: p.isGuest,
    bot: markedBot,
    sdkBot,
    scribeLocal: extra.local === true,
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

  const sdk = await createJazzWebSdk({ plugins: [chatPlugin()] });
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
  // Pass userName on join (JWT alone is not always enough for roster/chat).
  const room = client.conferences.join(
    {
      roomId: cfg.conferenceId,
      conferenceId: cfg.conferenceId,
      password: cfg.password || "",
    },
    withAnonymousJoin({ userName: cfg.displayName }),
  );

  const seenParticipants = new Set();
  let localParticipantId = null;
  // SDK `kicked` often has no participant and can fire before localParticipantId.
  let pendingKick = null;
  const capturers = new Map();
  const pendingRemoteIds = new Set();

  const emitJoined = (p, extra = {}) => {
    if (!p?.id || seenParticipants.has(p.id)) return;
    const isLocal =
      extra.local === true ||
      Boolean(localParticipantId && p.id === localParticipantId);
    const merged = { ...extra, local: isLocal || Boolean(extra.local) };
    seenParticipants.add(p.id);
    report("participant_joined", {
      participant_id: p.id,
      participant_name: p.name,
      detail: { ...participantSnapshot(p, merged), ...merged },
    });
  };

  const ATTACH_PENDING = Symbol("attach_pending");

  const releaseCapturer = (pid, { requeue = false, reason = "release" } = {}) => {
    if (!pid) return;
    const cap = capturers.get(pid);
    if (!cap) return;
    capturers.delete(pid);
    if (cap !== ATTACH_PENDING) {
      try {
        cap.processor?.disconnect?.();
      } catch (_) {}
      try {
        cap.mute?.disconnect?.();
      } catch (_) {}
      try {
        if (cap.audioEl) {
          cap.audioEl.pause();
          cap.audioEl.srcObject = null;
        }
      } catch (_) {}
      try {
        cap.ctx?.close?.();
      } catch (_) {}
    }
    report("bridge_status", {
      participant_id: pid,
      detail: { phase: "audio_track_released", reason },
    });
    if (requeue && !(localParticipantId && pid === localParticipantId)) {
      pendingRemoteIds.add(pid);
    }
  };

  const wireTrackEnded = (pid, stream) => {
    if (!pid || !stream || typeof stream.getAudioTracks !== "function") return;
    for (const track of stream.getAudioTracks()) {
      if (!track || track.__jazzScribeEndedHook) continue;
      track.__jazzScribeEndedHook = true;
      const onEnded = () => {
        report("bridge_status", {
          participant_id: pid,
          detail: { phase: "audio_track_ended", trackId: track.id || null },
        });
        // Drop capturer and re-queue so poll/addTrack can recover after network flap.
        releaseCapturer(pid, { requeue: true, reason: "track_ended" });
      };
      try {
        track.addEventListener("ended", onEnded);
      } catch (_) {
        track.onended = onEnded;
      }
    }
  };

  const attachAudio = async (pid, stream, { local = false, source = "unknown" } = {}) => {
    if (!pid || capturers.has(pid)) return;
    // Bot does not need its own mic for ASR; local media source may not be a MediaStream.
    if (local || (localParticipantId && pid === localParticipantId)) {
      pendingRemoteIds.delete(pid);
      report("bridge_status", {
        participant_id: pid,
        detail: { phase: "audio_track_skipped_local", source },
      });
      return;
    }
    const okStream =
      typeof MediaStream !== "undefined" &&
      stream instanceof MediaStream &&
      stream.getAudioTracks().length > 0;
    report("bridge_status", {
      participant_id: pid,
      detail: {
        phase: "track_subscribed",
        source,
        hasStream: okStream,
        trackCount: okStream ? stream.getAudioTracks().length : 0,
        streamType: stream == null ? "null" : typeof stream,
      },
    });
    report("bridge_status", {
      participant_id: pid,
      detail: {
        phase: "audio_track",
        source,
        hasStream: okStream,
        trackCount: okStream ? stream.getAudioTracks().length : 0,
        streamType: stream == null ? "null" : typeof stream,
      },
    });
    if (!okStream) {
      pendingRemoteIds.add(pid);
      return;
    }
    wireTrackEnded(pid, stream);
    // Reserve before await so overlapping addTrack/poll callers do not double-attach.
    capturers.set(pid, ATTACH_PENDING);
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
      pendingRemoteIds.delete(pid);
    } catch (e) {
      if (capturers.get(pid) === ATTACH_PENDING) capturers.delete(pid);
      pendingRemoteIds.add(pid);
      report("bridge_status", {
        participant_id: pid,
        detail: {
          phase: "audio_track_error",
          source,
          message: String(e?.message || e).slice(0, 200),
        },
      });
    }
  };

  const tryAttachExisting = async (pid, { source = "poll" } = {}) => {
    if (!pid || capturers.has(pid)) return;
    const isLocal = Boolean(localParticipantId && pid === localParticipantId);
    if (isLocal) {
      pendingRemoteIds.delete(pid);
      await attachAudio(pid, null, { local: true, source });
      return;
    }
    const existing = existingAudioStream(room, pid);
    await attachAudio(pid, existing, { local: false, source });
  };

  const unsubJoin = handleEvent(room.event$, "participantJoined", ({ payload }) => {
    const p = payload.participant;
    emitJoined(p);
    // Late joiners: try attach immediately + keep pending for poll retries.
    // Before localParticipantId is known, only queue — do not attach (local stream
    // may look remote and would reserve a capturer we cannot undo).
    if (p?.id) {
      const isLocal = Boolean(localParticipantId && p.id === localParticipantId);
      if (isLocal) {
        pendingRemoteIds.delete(p.id);
        return;
      }
      pendingRemoteIds.add(p.id);
      if (localParticipantId) {
        void tryAttachExisting(p.id, { source: "participantJoined" });
      }
    }
  });
  const unsubLeft = handleEvent(room.event$, "participantLeft", ({ payload }) => {
    const p = payload.participant;
    if (p?.id) {
      seenParticipants.delete(p.id);
      pendingRemoteIds.delete(p.id);
      // Free PCM graph so a later rejoin / new track can attach cleanly.
      releaseCapturer(p.id, { requeue: false, reason: "participant_left" });
    }
    const isLocal = Boolean(localParticipantId && p?.id === localParticipantId);
    report("participant_left", {
      participant_id: p.id,
      participant_name: p.name,
      detail: participantSnapshot(p, { local: isLocal }),
    });
  });
  const currentLocalId = () => {
    if (localParticipantId) return localParticipantId;
    try {
      const id = room.localParticipant?.get?.()?.id || null;
      if (id) localParticipantId = id;
      return id;
    } catch (_) {
      return null;
    }
  };
  // Room-closed signal. sdk_session.mjs polls sessionHooks.leaveRequested every
  // 200 ms, so one flag is enough to end the session without waiting for dwell.
  let roomEnded = null;
  const markRoomEnded = ({ reason }) => {
    if (roomEnded) return;
    roomEnded = reason;
    report("room_ended", { detail: { reason } });
    for (const other of [...capturers.keys()]) {
      releaseCapturer(other, { requeue: false, reason: "room_ended" });
    }
    send({ type: "leave_requested", reason });
  };

  const reportKick = (pid, name, reason) => {
    const why = String(reason || "kicked").slice(0, 200);
    if (pid) {
      seenParticipants.delete(pid);
      pendingRemoteIds.delete(pid);
      releaseCapturer(pid, { requeue: false, reason: "kicked" });
    }
    for (const other of [...capturers.keys()]) {
      if (other !== pid) releaseCapturer(other, { requeue: false, reason: "kicked" });
    }
    if (!pid) return;
    report("kicked", {
      participant_id: pid,
      participant_name: name || null,
      detail: {
        reason: why,
        local: Boolean(localParticipantId && pid === localParticipantId),
      },
    });
  };
  // Local (and room) kick is a separate SDK event. Without it the roster
  // keeps left_at empty, so the next live join is not a rejoin.
  const unsubKicked = handleEvent(room.event$, "kicked", ({ payload }) => {
    const reason = payload?.reason || "kicked";
    const p = payload?.participant;
    const pid = p?.id || currentLocalId();
    if (!pid) {
      pendingKick = { reason: String(reason).slice(0, 200), name: p?.name || null };
      for (const other of [...capturers.keys()]) {
        releaseCapturer(other, { requeue: false, reason: "kicked" });
      }
      return;
    }
    pendingKick = null;
    reportKick(pid, p?.name || null, reason);
  });
  // Conference closed by the other side. The SDK reports it as "leave" with
  // reason "callEnd" (remote end), versus "localEnd" when we leave ourselves.
  // Without this the bridge sat on its dwell timer for the full 15 minutes
  // after everyone had gone, and the operator had to press Ctrl+C.
  const unsubLeave = handleEvent(room.event$, "leave", ({ payload }) => {
    const reason = String(payload?.reason || "leave").slice(0, 40);
    report("bridge_status", { detail: { phase: "room_left", reason } });
    if (reason === "callEnd") {
      // Room is over for good: let the session stop instead of dwelling.
      markRoomEnded({ reason: "callEnd" });
    }
  });

  // The room object is destroyed when the conference is torn down. Covers SDK
  // builds that destroy the room without emitting a leave reason.
  const unsubDestroy = handleEvent(room.event$, "destroy", () => {
    report("bridge_status", { detail: { phase: "room_destroyed" } });
    markRoomEnded({ reason: "destroy" });
  });

  // Connection dropped and did not recover = the room is effectively gone.
  const unsubDisconnected = handleEvent(room.event$, "disconnected", () => {
    report("bridge_status", { detail: { phase: "room_disconnected" } });
    markRoomEnded({ reason: "disconnected" });
  });

  const unsubUpdate = handleEvent(
    room.event$,
    "participantUpdate",
    ({ payload }) => {
      const p = payload.participant || payload;
      const isLocal = Boolean(localParticipantId && p?.id === localParticipantId);
      report("participant_updated", {
        participant_id: p.id,
        participant_name: p.name,
        detail: participantSnapshot(p, { local: isLocal }),
      });
    },
  );

  const unsubTrack = handleEvent(room.event$, "addTrack", async ({ payload }) => {
    if (!isAudioMediaType(payload.mediaType)) return;
    report("bridge_status", {
      participant_id: payload.participantId,
      detail: {
        phase: "track_subscribed",
        source: "addTrack",
        mediaType: payload.mediaType,
        hasStream:
          typeof MediaStream !== "undefined" &&
          payload.stream instanceof MediaStream,
      },
    });
    await attachAudio(payload.participantId, payload.stream, {
      source: "addTrack",
    });
  });

  // Some SDK builds emit trackAdded / userMediaAdded instead of / in addition to addTrack.
  const unsubTrackAlt = handleEvent(
    room.event$,
    "trackAdded",
    async ({ payload }) => {
      const mediaType = payload?.mediaType || payload?.type;
      const pid = payload?.participantId || payload?.participant?.id;
      const stream = payload?.stream;
      const hasAudioTracks =
        typeof MediaStream !== "undefined" &&
        stream instanceof MediaStream &&
        stream.getAudioTracks().length > 0;
      // Require explicit audio mediaType, or a MediaStream that already has audio tracks.
      // Missing type + non-audio stream must not reserve capturers and block later audio.
      if (mediaType) {
        if (!isAudioMediaType(mediaType)) return;
      } else if (!hasAudioTracks) {
        return;
      }
      report("bridge_status", {
        participant_id: pid,
        detail: { phase: "track_subscribed", source: "trackAdded", mediaType },
      });
      if (pid) await attachAudio(pid, stream, { source: "trackAdded" });
    },
  );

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
    const localId = local?.id || null;
    localParticipantId = localId;
    if (localId) pendingRemoteIds.delete(localId);

    for (const p of roster) {
      if (!p?.id) continue;
      const isLocal = Boolean(localId && p.id === localId);
      const alreadySeen = seenParticipants.has(p.id);
      emitJoined(p, { synced: true, local: isLocal });
      if (isLocal) {
        // Join may have fired before localId was known — enrich bot mark.
        if (alreadySeen) {
          report("participant_updated", {
            participant_id: p.id,
            participant_name: p.name,
            detail: participantSnapshot(p, { local: true }),
          });
        }
        pendingRemoteIds.delete(p.id);
        await attachAudio(p.id, null, { local: true });
        continue;
      }
      const existing = existingAudioStream(room, p.id);
      if (existing) await attachAudio(p.id, existing, { source: "roster_sync" });
      else pendingRemoteIds.add(p.id);
    }

    // A kick during connect has no id yet. Flush after roster joins so
    // left_at is set on the person who just joined, not before they exist.
    if (pendingKick && localId) {
      const saved = pendingKick;
      pendingKick = null;
      reportKick(localId, saved.name, saved.reason);
    }

    // Retry attach for remotes whose tracks arrive after join (e.g. unmuted later).
    const attachPoll = setInterval(() => {
      for (const pid of [...pendingRemoteIds]) {
        if (localParticipantId && pid === localParticipantId) {
          pendingRemoteIds.delete(pid);
          continue;
        }
        if (capturers.has(pid) && capturers.get(pid) !== ATTACH_PENDING) {
          pendingRemoteIds.delete(pid);
          continue;
        }
        if (capturers.get(pid) === ATTACH_PENDING) continue;
        void tryAttachExisting(pid, { source: "poll" });
      }
    }, 2000);
    window.__jazzScribeAttachPoll = attachPoll;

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

  // Text chat via chatPlugin (#67). Failures are non-fatal (chatAvailable may be false).
  let chatService = null;
  let unsubChat = null;
  try {
    chatService = getChatService(room);
    const emitChat = (msg, sourceTag) => {
      if (!msg) return;
      report("chat_message", {
        participant_id: msg.participantId ?? msg.participant_id ?? null,
        participant_name: msg.participantName ?? msg.participant_name ?? null,
        detail: {
          message_id: String(msg.id || msg.messageId || ""),
          text: String(msg.text || ""),
          created_at:
            msg.timestamp ||
            msg.createdAt ||
            new Date().toISOString(),
          source: sourceTag,
        },
      });
    };
    if (chatService?.event$?.subscribe) {
      unsubChat = chatService.event$.subscribe((ev) => {
        const kind = ev?.type || ev?.kind;
        if (kind === "messageReceived" || kind === "messageSent") {
          emitChat(ev.message || ev.payload || ev, "sdk-chat-plugin");
        }
      });
    }
    report("bridge_status", {
      detail: {
        phase: "chat_ready",
        hasSend: typeof chatService?.sendMessage === "function",
        hasGetMessages: typeof chatService?.getMessages === "function",
      },
    });
  } catch (e) {
    report("bridge_status", {
      detail: {
        phase: "chat_unavailable",
        message: String(e?.message || e).slice(0, 300),
      },
    });
  }

  window.__jazzScribeRoom = room;
  window.__jazzScribeChatSend = async (text) => {
    if (!chatService || typeof chatService.sendMessage !== "function") {
      return { ok: false, reason: "chat_unavailable" };
    }
    await chatService.sendMessage(String(text || ""));
    return { ok: true };
  };
  /**
   * Live rename: public JazzRoom has no setUserName/updateParticipantName.
   * Uses ditox room context + Next ``$room.updateParticipantName``.
   */
  window.__jazzScribeSetDisplayName = async (name) => {
    try {
      const result = await applyDisplayName(room, name);
      const phase = result.ok ? "display_name_set" : "display_name_failed";
      report("bridge_status", {
        detail: {
          phase,
          ok: result.ok,
          observed: result.observed,
          canEditOwnName: result.canEditOwnName,
          before: result.before,
          after: result.after,
          name: result.name,
          reason: result.reason || null,
          tried: result.tried,
        },
      });
      return result;
    } catch (e) {
      const message = String(e?.message || e).slice(0, 300);
      report("bridge_status", {
        detail: { phase: "display_name_failed", ok: false, message },
      });
      return { ok: false, reason: message, tried: [] };
    }
  };
  window.__jazzScribeLeave = async ({ endConference = false } = {}) => {
    try {
      if (typeof room.leave === "function") {
        await room.leave({ endConference: Boolean(endConference) });
      } else if (typeof room.destroy === "function") {
        await room.destroy();
      }
      return { ok: true };
    } catch (e) {
      return { ok: false, message: String(e?.message || e).slice(0, 300) };
    }
  };
  window.__jazzScribeCleanup = () => {
    try {
      if (window.__jazzScribeAttachPoll) {
        clearInterval(window.__jazzScribeAttachPoll);
        window.__jazzScribeAttachPoll = null;
      }
    } catch (_) {}
    try {
      if (typeof unsubChat === "function") unsubChat();
      else if (unsubChat?.unsubscribe) unsubChat.unsubscribe();
    } catch (_) {}
    try {
      unsubJoin();
    } catch (_) {}
    try {
      unsubLeft();
    } catch (_) {}
    try {
      unsubKicked();
    } catch (_) {}
    try {
      unsubLeave();
    } catch (_) {}
    try {
      unsubDestroy();
    } catch (_) {}
    try {
      unsubDisconnected();
    } catch (_) {}
    try {
      unsubUpdate();
    } catch (_) {}
    try {
      unsubTrack();
    } catch (_) {}
    try {
      unsubTrackAlt();
    } catch (_) {}
    for (const [pid, c] of capturers.entries()) {
      if (c === ATTACH_PENDING) continue;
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
  return {
    ok: true,
    capturerCount: capturers.size,
    chatAvailable: Boolean(chatService?.sendMessage),
  };
};
