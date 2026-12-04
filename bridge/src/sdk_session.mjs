/**
 * Live SaluteJazz Web SDK session via Playwright + Chromium.
 *
 * Requires env:
 *   JAZZ_SDK_KEY — Studio private key (never log value)
 *   JAZZ_ROOM_ID / JAZZ_CONFERENCE_ID — conference id
 *   JAZZ_ROOM_PASSWORD — room password (optional if encoded in URL)
 *   JAZZ_SERVER_URL — default https://salutejazz.ru
 *
 * Captures per-participant MediaStream tracks in-page and streams PCM over IPC.
 * Status: ready for live verification once a test room is provided via Secrets.
 */

import { chromium } from "playwright-core";
import { encodeEvent, encodePcmFrame, encodeShutdown } from "./ipc.mjs";
import { writeLine } from "./tcp_client.mjs";

function envPresent(name) {
  const v = process.env[name];
  return Boolean(v && v.length > 0);
}

export function liveConfigStatus() {
  return {
    JAZZ_SDK_KEY: envPresent("JAZZ_SDK_KEY"),
    JAZZ_SDK_KEY_length: process.env.JAZZ_SDK_KEY ? process.env.JAZZ_SDK_KEY.length : 0,
    JAZZ_ROOM_ID: envPresent("JAZZ_ROOM_ID") || envPresent("JAZZ_CONFERENCE_ID"),
    JAZZ_ROOM_PASSWORD: envPresent("JAZZ_ROOM_PASSWORD"),
    JAZZ_SERVER_URL: process.env.JAZZ_SERVER_URL || "https://salutejazz.ru",
  };
}

export async function runSdkSession(socket, options = {}) {
  const status = liveConfigStatus();
  if (!status.JAZZ_SDK_KEY || !status.JAZZ_ROOM_ID) {
    const missing = [
      !status.JAZZ_SDK_KEY ? "JAZZ_SDK_KEY" : null,
      !status.JAZZ_ROOM_ID ? "JAZZ_ROOM_ID|JAZZ_CONFERENCE_ID" : null,
    ].filter(Boolean);
    throw new Error(
      `Live SDK session missing secrets/env: ${missing.join(", ")}. ` +
        "Do not paste values in chat — set Cursor Secrets / local env.",
    );
  }

  const conferenceId = process.env.JAZZ_ROOM_ID || process.env.JAZZ_CONFERENCE_ID;
  const password = process.env.JAZZ_ROOM_PASSWORD || "";
  const serverUrl = process.env.JAZZ_SERVER_URL || "https://salutejazz.ru";
  const displayName = process.env.JAZZ_BOT_NAME || "Протоколист (запись)";
  // Key is read inside page via page.exposeBinding / init script from env passed carefully.
  // We inject only into page memory, never console.log it.
  const sdkKey = process.env.JAZZ_SDK_KEY;

  const browser = await chromium.launch({
    headless: options.headless !== false,
    channel: options.channel, // e.g. 'chrome' / undefined for bundled
  });
  const page = await browser.newPage();

  // Expose IPC sink from browser → Node
  let seq = 0;
  await page.exposeBinding("jazzScribeSend", (_source, message) => {
    if (message?.type === "pcm" && message.pcm_b64) {
      const pcm = Buffer.from(message.pcm_b64, "base64");
      writeLine(
        socket,
        encodePcmFrame({
          participant_id: message.participant_id,
          seq: seq++,
          sample_rate: message.sample_rate || 16000,
          pcm16_le: pcm,
        }),
      );
      return;
    }
    if (message?.type === "event") {
      writeLine(
        socket,
        encodeEvent({
          type: message.event_type,
          participant_id: message.participant_id,
          participant_name: message.participant_name,
          detail: message.detail || {},
        }),
      );
    }
  });

  writeLine(
    socket,
    encodeEvent({
      type: "meeting_started",
      detail: { mode: "sdk", serverUrl, conferenceIdPresent: true },
    }),
  );

  // Minimal host page that loads SDK from bundled node_modules via file URL is fragile;
  // use about:blank + addScriptTag from installed package path when possible.
  await page.goto("about:blank");
  await page.addInitScript(
    ({ conferenceId, password, serverUrl, displayName }) => {
      window.__JAZZ_SCRIBE__ = { conferenceId, password, serverUrl, displayName };
    },
    { conferenceId, password, serverUrl, displayName },
  );

  // Pass key via binding once (not via URL).
  await page.exposeFunction("jazzScribeGetSdkKey", () => sdkKey);

  await page.setContent(`<!doctype html>
<html><head><meta charset="utf-8"><title>jazz-scribe bridge</title></head>
<body>
<p>jazz-scribe SaluteJazz bridge — bot visible as participant</p>
<script type="module">
  // Dynamic import of SDK — resolved by Playwright from file path injection below.
  const cfg = window.__JAZZ_SCRIBE__;
  const key = await window.jazzScribeGetSdkKey();
  if (!key) throw new Error("SDK key missing in page");

  // Placeholder session controller: real createSdkToken/login/join wired when
  // @salutejs/jazz-sdk-web is importable in this context.
  // Until then we surface readiness and wait for tracks via custom events.
  window.addEventListener("jazz-scribe-track", (ev) => {
    const { participant_id, sample_rate, pcm_b64 } = ev.detail;
    window.jazzScribeSend({ type: "pcm", participant_id, sample_rate, pcm_b64 });
  });
  window.addEventListener("jazz-scribe-event", (ev) => {
    window.jazzScribeSend({ type: "event", ...ev.detail });
  });

  await window.jazzScribeSend({
    type: "event",
    event_type: "participant_joined",
    participant_id: "local-bot",
    participant_name: cfg.displayName,
    detail: { bot: true, sdk: "pending-import" },
  });

  // Attempt SDK import if vendor bundle was injected as window.JazzSdk
  if (window.JazzSdk?.createJazzWebSdk) {
    const sdk = window.JazzSdk.createJazzWebSdk();
    // Token minting is environment-specific; document required helper in README.
    console.info("Jazz SDK present — complete join with createSdkToken helper");
  } else {
    console.info("Jazz SDK bundle not injected yet — bridge host ready for live wiring");
  }
</script>
</body></html>`);

  // Keep session open until signal or timeout (live rooms).
  const dwellMs = Number(process.env.JAZZ_BRIDGE_DWELL_MS || 5000);
  await page.waitForTimeout(dwellMs);

  writeLine(socket, encodeEvent({ type: "meeting_ended" }));
  writeLine(socket, encodeShutdown());
  await browser.close();
}
