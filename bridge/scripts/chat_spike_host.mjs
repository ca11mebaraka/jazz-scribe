import {
  createJazzWebSdk,
  createJazzClient,
  createSdkToken,
} from "@salutejs/jazz-sdk-web";
import { chatPlugin, getChatService } from "@salutejs/jazz-sdk-web-plugins";

function readAtom(v) {
  if (v == null) return undefined;
  if (typeof v === "function") {
    try { return v(); } catch { return undefined; }
  }
  if (typeof v.get === "function") {
    try { return v.get(); } catch { return undefined; }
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

window.__chatSpikeRun = async function chatSpikeRun(cfg) {
  const out = {
    sdkVersionHint: "26.11.23",
    phases: [],
    jazzRoomKeys: [],
    chat: null,
    detailsRestrictions: null,
    userInfoFeatures: null,
    errors: [],
  };
  const phase = (name, extra = {}) => {
    out.phases.push({ name, ...extra, t: Date.now() });
  };

  try {
    phase("sdk_init_with_chatPlugin");
    const sdk = await createJazzWebSdk({ plugins: [chatPlugin()] });
    const client = await createJazzClient(sdk, { serverUrl: cfg.serverUrl });

    phase("token");
    const tokenResult = await createSdkToken(cfg.sdkKey, {
      iss: "jazz-scribe-chat-spike",
      userName: cfg.displayName || "Протоколист (запись)",
      sub: "jazz-scribe-chat-spike",
    });
    const sdkToken =
      typeof tokenResult === "string"
        ? tokenResult
        : tokenResult.sdkToken || tokenResult.token;
    if (!sdkToken) throw new Error("empty sdk token");
    await client.auth.loginBySdkToken(sdkToken);

    try {
      const ui = readAtom(client.auth.userInfo);
      out.userInfoFeatures = ui?.features
        ? {
            chatAvailable: ui.features.chatAvailable ?? null,
            keys: Object.keys(ui.features).slice(0, 40),
          }
        : { chatAvailable: null, keys: [] };
    } catch (e) {
      out.errors.push({ phase: "userInfo", ...safeErr(e) });
    }

    let conferenceId = cfg.conferenceId || "";
    let password = cfg.password || "";

    if (!conferenceId) {
      const createFn =
        client.conferences.createRoom || client.conferences.createConference;
      if (typeof createFn !== "function") {
        throw new Error(
          `no createRoom/createConference; keys=${Object.keys(client.conferences || {}).sort().join(",")}`,
        );
      }
      phase("createRoom");
      const created = await createFn.call(client.conferences, {
        title: "jazz-scribe-chat-spike",
        guestEnabled: true,
        lobbyEnabled: false,
      });
      conferenceId = created.roomId || created.id || "";
      password = created.password || "";
      phase("createRoom_ok", {
        idPresent: Boolean(conferenceId),
        passwordPresent: Boolean(password),
        roomType: created.roomType || null,
        responseKeys: Object.keys(created || {}).sort(),
      });
    }

    if (typeof client.conferences.getDetails === "function") {
      try {
        phase("getDetails");
        const details = await client.conferences.getDetails({
          roomId: conferenceId,
          conferenceId,
          password: password || "",
        });
        const rr = details?.roomRestrictions || details?.restrictions || null;
        out.detailsRestrictions = rr
          ? {
              chatAllowed: rr.chatAllowed ?? null,
              guestAllowed: rr.guestAllowed ?? null,
              keys: Object.keys(rr),
            }
          : null;
        phase("getDetails_ok", { hasRestrictions: Boolean(rr) });
      } catch (e) {
        out.errors.push({ phase: "getDetails", ...safeErr(e) });
      }
    }

    phase("join");
    const room = client.conferences.join({
      roomId: conferenceId,
      conferenceId,
      password: password || "",
    });
    out.jazzRoomKeys = Object.keys(room || {}).sort();
    await room.ready();
    phase("joined", { status: readAtom(room.status) || null });

    const perms = readAtom(room.userPermissions);
    out.userPermissionsSample = perms
      ? {
          canSendReaction: perms.canSendReaction ?? null,
          canSendMessage: perms.canSendMessage ?? null,
          keys: Object.keys(perms).slice(0, 40),
        }
      : null;

    // JazzRoom public surface: no sendMessage expected
    out.jazzRoomHasSendMessage = typeof room.sendMessage === "function";
    out.jazzRoomHasSendReaction = typeof room.sendReaction === "function";

    let chat = null;
    try {
      phase("getChatService");
      chat = getChatService(room);
      out.chat = {
        resolved: Boolean(chat),
        keys: chat ? Object.keys(chat).sort() : [],
        hasSendMessage: typeof chat?.sendMessage === "function",
        hasGetMessages: typeof chat?.getMessages === "function",
        hasEvent$: Boolean(chat?.event$),
        canSendMessage: chat?.permissions
          ? readAtom(chat.permissions.canSendMessage) ?? null
          : null,
      };
    } catch (e) {
      out.errors.push({ phase: "getChatService", ...safeErr(e) });
      out.chat = { resolved: false, error: safeErr(e) };
    }

    if (chat?.getMessages) {
      try {
        phase("getMessages");
        const msgs = await chat.getMessages();
        out.chat.historyCount = Array.isArray(msgs) ? msgs.length : null;
        out.chat.historySampleKeys =
          Array.isArray(msgs) && msgs[0] ? Object.keys(msgs[0]) : [];
      } catch (e) {
        out.errors.push({ phase: "getMessages", ...safeErr(e) });
        out.chat.historyError = safeErr(e);
      }
    }

    if (chat?.sendMessage) {
      try {
        phase("sendMessage");
        const events = [];
        const sub = chat.event$?.subscribe?.((ev) => {
          events.push({ type: ev?.type, id: ev?.payload?.id || null });
        });
        await chat.sendMessage("jazz-scribe chat spike ping");
        await new Promise((r) => setTimeout(r, 2000));
        try { sub?.unsubscribe?.(); } catch {}
        out.chat.sendOk = true;
        out.chat.eventsAfterSend = events.slice(0, 10);
        // refresh history
        try {
          const msgs2 = await chat.getMessages();
          out.chat.historyCountAfterSend = Array.isArray(msgs2)
            ? msgs2.length
            : null;
        } catch (e) {
          out.chat.historyAfterSendError = safeErr(e);
        }
      } catch (e) {
        out.errors.push({ phase: "sendMessage", ...safeErr(e) });
        out.chat.sendOk = false;
        out.chat.sendError = safeErr(e);
      }
    }

    try {
      await room.leave({ endConference: true });
      phase("left");
    } catch (e) {
      out.errors.push({ phase: "leave", ...safeErr(e) });
    }

    out.ok = true;
  } catch (e) {
    out.ok = false;
    out.errors.push({ phase: "fatal", ...safeErr(e) });
  }
  return out;
};

window.__chatSpikeReady = true;
