/**
 * Live SaluteJazz Web SDK session via Playwright + Chromium.
 *
 * Requires env:
 *   JAZZ_SDK_KEY — Studio private key (never log value)
 *   JAZZ_ROOM_ID / JAZZ_CONFERENCE_ID — conference id
 *   JAZZ_ROOM_PASSWORD — room password (optional if encoded in URL)
 *   JAZZ_SERVER_URL — default https://salutejazz.ru
 *   JAZZ_BOT_NAME — display name (default «Протоколист (запись)»)
 *   JAZZ_BRIDGE_DWELL_MS — how long to stay connected (default 900000 = 15m)
 *   JAZZ_PCM_CAPTURER — auto|worklet|scriptprocessor (default auto; issue #56)
 *
 * Captures per-participant MediaStream tracks in-page and streams PCM over IPC.
 */

import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { encodeEvent, encodePcmFrame, encodeShutdown } from "./ipc.mjs";
import { writeLine } from "./tcp_client.mjs";
import { parseRoomUrl, resolveRoomPassword } from "./psw_codec.mjs";
import { chromiumLaunchOptions } from "./browser_launch.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BRIDGE_ROOT = path.resolve(__dirname, "..");
const BUNDLE_PATH = path.join(BRIDGE_ROOT, "browser", "join_host.bundle.js");

function envPresent(name) {
  const v = process.env[name];
  return Boolean(v && v.length > 0);
}

export function resolveLiveRoomConfig() {
  const fromUrl = process.env.JAZZ_ROOM_URL
    ? parseRoomUrl(process.env.JAZZ_ROOM_URL)
    : null;
  const conferenceId =
    process.env.JAZZ_ROOM_ID ||
    process.env.JAZZ_CONFERENCE_ID ||
    fromUrl?.roomId ||
    "";
  const passwordRaw =
    process.env.JAZZ_ROOM_PASSWORD || fromUrl?.password || "";
  const password = resolveRoomPassword(passwordRaw);
  const serverUrl =
    process.env.JAZZ_SERVER_URL || fromUrl?.serverUrl || "https://salutejazz.ru";
  return { conferenceId, password, serverUrl };
}

export function liveConfigStatus() {
  const room = resolveLiveRoomConfig();
  return {
    JAZZ_SDK_KEY: envPresent("JAZZ_SDK_KEY"),
    JAZZ_SDK_KEY_length: process.env.JAZZ_SDK_KEY ? process.env.JAZZ_SDK_KEY.length : 0,
    JAZZ_ROOM_ID: Boolean(room.conferenceId),
    JAZZ_ROOM_PASSWORD: Boolean(room.password),
    JAZZ_ROOM_URL: envPresent("JAZZ_ROOM_URL"),
    JAZZ_SERVER_URL: room.serverUrl,
    JAZZ_BOT_NAME: process.env.JAZZ_BOT_NAME || "Протоколист (запись)",
  };
}

export function browserJoinConfigFromEnv() {
  const { conferenceId, password, serverUrl } = resolveLiveRoomConfig();
  return {
    publicConfig: {
      conferenceId,
      serverUrl,
      displayName: process.env.JAZZ_BOT_NAME || "Протоколист (запись)",
    },
    secretConfig: {
      password,
      sdkKey: process.env.JAZZ_SDK_KEY,
    },
  };
}

function safeDetail(detail) {
  // Never forward secret-like keys into IPC/logs.
  if (!detail || typeof detail !== "object") return {};
  const out = {};
  for (const [k, v] of Object.entries(detail)) {
    const key = String(k).toLowerCase();
    if (
      key.includes("password") ||
      key.includes("secret") ||
      key.includes("token") ||
      key.includes("sdk_key") ||
      key.includes("sdkkey") ||
      key.includes("authorization")
    ) {
      continue;
    }
    if (typeof v === "string" && v.length > 500) {
      out[k] = `${v.slice(0, 500)}…`;
    } else {
      out[k] = v;
    }
  }
  return out;
}

async function startBundleServer(bundleJs) {
  // ESM bundle required for chatPlugin (import.meta.url / workers). See spike #62.
  const html = `<!doctype html>
<html><head><meta charset="utf-8"><title>jazz-scribe bridge</title></head>
<body>
<p id="status">jazz-scribe SaluteJazz bridge loading…</p>
<script type="module">
  import "/join_host.bundle.js";
  window.__jazzScribeReady = true;
  document.getElementById("status").textContent = "bundle ready";
</script>
</body></html>`;

  const server = createServer((req, res) => {
    if (req.url === "/" || req.url === "/index.html") {
      res.writeHead(200, { "content-type": "text/html; charset=utf-8" });
      res.end(html);
      return;
    }
    if (req.url === "/join_host.bundle.js") {
      res.writeHead(200, { "content-type": "application/javascript; charset=utf-8" });
      res.end(bundleJs);
      return;
    }
    res.writeHead(404);
    res.end("not found");
  });

  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  return { server, origin: `http://127.0.0.1:${port}` };
}

export async function runSdkSession(socket, options = {}) {
  const sessionHooks = options.sessionHooks || null;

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

  const { publicConfig, secretConfig } = browserJoinConfigFromEnv();
  const { conferenceId, serverUrl, displayName } = publicConfig;
  const { password, sdkKey } = secretConfig;
  const dwellMs = Number(process.env.JAZZ_BRIDGE_DWELL_MS || 900_000);
  if (!conferenceId) {
    throw new Error(
      "Live SDK session missing JAZZ_ROOM_ID / JAZZ_CONFERENCE_ID / JAZZ_ROOM_URL.",
    );
  }

  let bundleJs;
  try {
    bundleJs = await readFile(BUNDLE_PATH, "utf8");
  } catch {
    throw new Error(
      `Missing browser bundle at ${BUNDLE_PATH}. Run: npm run build:browser`,
    );
  }

  const { server, origin } = await startBundleServer(bundleJs);

  // SaluteJazz API CORS + Playwright's default `--mute-audio` (silent PCM):
  // see browser_launch.mjs / issue #16.
  const browser = await chromium.launch(
    chromiumLaunchOptions({ headless: options.headless !== false }),
  );
  const context = await browser.newContext({
    permissions: ["microphone", "camera"],
    bypassCSP: true,
  });
  const page = await context.newPage();

  let seq = 0;
  const pcmByParticipant = new Map();
  const emitEvent = (partial) => {
    writeLine(
      socket,
      encodeEvent({
        type: partial.type,
        participant_id: partial.participant_id,
        participant_name: partial.participant_name,
        detail: safeDetail(partial.detail || {}),
      }),
    );
  };

  // Secrets via bindings only — never put into page URL, console, or evaluate args that tools may log.
  await page.exposeFunction("jazzScribeGetSdkKey", () => sdkKey);
  await page.exposeFunction("jazzScribeGetRoomPassword", () => password);

  await page.exposeBinding("jazzScribeSend", (_source, message) => {
    if (message?.type === "pcm" && message.pcm_b64) {
      if (sessionHooks && sessionHooks.pcmCaptureEnabled === false) {
        return;
      }
      const pcm = Buffer.from(message.pcm_b64, "base64");
      const pid = message.participant_id || "unknown";
      const prev = pcmByParticipant.get(pid) || { frames: 0, bytes: 0 };
      prev.frames += 1;
      prev.bytes += pcm.length;
      pcmByParticipant.set(pid, prev);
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
    if (message?.type === "leave_requested") {
      // The room ended on the other side (leave: callEnd / destroy /
      // disconnected). End the session now instead of dwelling to dwellMs.
      const reason = String(message.reason || "room_ended").slice(0, 40);
      console.error(`Room ended (${reason}); stopping bridge`);
      if (sessionHooks) sessionHooks.leaveRequested = true;
      return;
    }
    if (message?.type === "event") {
      const eventType = message.event_type || "bridge_status";
      // Map unknown bridge diagnostics into detail-bearing events the store accepts.
      const known = new Set([
        "meeting_started",
        "meeting_ended",
        "participant_joined",
        "participant_left",
        "kicked",
        "participant_updated",
        "bridge_reconnected",
        "bridge_status",
        "chat_message",
        "chat_message_edited",
        "chat_message_deleted",
        "scribe_command",
        "scribe_state",
        "scribe_reply",
        "chat_gap",
        "room_ended",
      ]);
      emitEvent({
        type: known.has(eventType) ? eventType : "bridge_status",
        participant_id: message.participant_id,
        participant_name: message.participant_name,
        detail: {
          ...(message.detail || {}),
          ...(known.has(eventType) ? {} : { original_type: eventType }),
        },
      });
    }
  });

  emitEvent({
    type: "meeting_started",
    detail: {
      mode: "sdk",
      serverUrlPresent: true,
      conferenceIdPresent: true,
      displayName,
      headless: options.headless !== false,
      dwellMs,
      // Playwright mute-audio ignored so remote WebRTC PCM has energy (#16).
      muteAudioIgnored: true,
    },
  });

  page.on("console", (msg) => {
    // Never print secrets; truncate page console for diagnostics only.
    const text = msg.text().slice(0, 300);
    if (/sdk.?key|password|token|authorization/i.test(text)) return;
    console.error(`[page:${msg.type()}] ${text}`);
  });
  page.on("pageerror", (err) => {
    const text = String(err?.message || err).slice(0, 300);
    if (/sdk.?key|password|token|authorization/i.test(text)) return;
    console.error(`[pageerror] ${text}`);
  });

  try {
    await page.goto(origin + "/", { waitUntil: "load" });
    await page.waitForFunction(() => window.__jazzScribeReady === true, null, {
      timeout: 30_000,
    });

    const pcmCapturer = String(process.env.JAZZ_PCM_CAPTURER || "auto")
      .trim()
      .toLowerCase() || "auto";

    const startResult = await page.evaluate(
      async ({ conferenceId, serverUrl, displayName, pcmCapturer }) => {
        try {
          const sdkKey = await window.jazzScribeGetSdkKey();
          const password = await window.jazzScribeGetRoomPassword();
          const result = await window.__jazzScribeStart({
            conferenceId,
            password,
            serverUrl,
            displayName,
            sdkKey,
            pcmCapturer,
          });
          return { ok: true, result };
        } catch (e) {
          return {
            ok: false,
            name: e?.name || "Error",
            message: String(e?.message || e).slice(0, 500),
            reason: e?.reason ? String(e.reason).slice(0, 300) : undefined,
          };
        }
      },
      { conferenceId, serverUrl, displayName, pcmCapturer },
    );

    if (!startResult.ok) {
      emitEvent({
        type: "bridge_status",
        detail: {
          phase: "join_failed",
          name: startResult.name,
          message: startResult.message,
          reason: startResult.reason,
        },
      });
      console.error(
        `SDK join failed: ${startResult.name}: ${startResult.message}`,
      );
      // Stay briefly so ingest flushes diagnostics, then end.
      await page.waitForTimeout(2_000);
    } else {
      console.error(`SDK join connected; dwelling ${dwellMs}ms`);
      let leaveRequested = false;
      if (sessionHooks) {
        sessionHooks.onChatSend = async (text) => {
          try {
            const res = await page.evaluate(async (t) => {
              if (typeof window.__jazzScribeChatSend !== "function") {
                return { ok: false, reason: "no_chat_fn" };
              }
              return await window.__jazzScribeChatSend(t);
            }, text);
            if (!res?.ok) {
              console.error(`[control] chat_send failed: ${res?.reason || res?.message || "unknown"}`);
            }
          } catch (err) {
            console.error(`[control] chat_send error: ${err?.message || err}`);
          }
        };
        sessionHooks.onLeaveRoom = async (endConference) => {
          leaveRequested = true;
          try {
            await page.evaluate(async (end) => {
              if (typeof window.__jazzScribeLeave === "function") {
                return await window.__jazzScribeLeave({ endConference: end });
              }
              return { ok: false };
            }, Boolean(endConference));
          } catch (err) {
            console.error(`[control] leave_room error: ${err?.message || err}`);
          }
        };
        sessionHooks.onSetPcmCapture = async (enabled) => {
          sessionHooks.pcmCaptureEnabled = enabled;
          // Python pcm_silence watchdog re-sends enabled=true to nudge resume.
          if (!enabled) return;
          try {
            const res = await page.evaluate(async () => {
              if (typeof window.__jazzScribeResumePcm !== "function") {
                return { ok: false, reason: "no_resume_pcm_fn" };
              }
              return await window.__jazzScribeResumePcm();
            });
            if (res?.ok) {
              console.log(
                `[control] set_pcm_capture resume: ${JSON.stringify({
                  resumedCtx: res.resumedCtx ?? null,
                  requeued: res.requeued ?? null,
                  pending: res.pending ?? null,
                })}`,
              );
            }
          } catch (err) {
            console.error(
              `[control] set_pcm_capture resume error: ${err?.message || err}`,
            );
          }
        };
        sessionHooks.onSetDisplayName = async (name) => {
          try {
            const res = await page.evaluate(async (n) => {
              if (typeof window.__jazzScribeSetDisplayName !== "function") {
                return { ok: false, reason: "no_set_display_name_fn" };
              }
              return await window.__jazzScribeSetDisplayName(n);
            }, name);
            const summary = {
              ok: Boolean(res?.ok),
              observed: res?.observed ?? null,
              canEditOwnName: res?.canEditOwnName ?? null,
              reason: res?.reason || res?.message || null,
              before: res?.before ?? null,
              after: res?.after ?? null,
              name: typeof name === "string" ? name.slice(0, 80) : null,
              tried: Array.isArray(res?.tried)
                ? res.tried.map((t) => `${t.via}:${t.ok ? "ok" : t.reason || "fail"}`)
                : [],
            };
            if (res?.ok) {
              console.log(`[control] set_display_name ok: ${JSON.stringify(summary)}`);
            } else {
              console.error(
                `[control] set_display_name failed: ${JSON.stringify(summary)}`,
              );
            }
          } catch (err) {
            console.error(`[control] set_display_name error: ${err?.message || err}`);
          }
        };
      }
      // Wait for participants / speech up to dwellMs, abortable via SIGINT or leave.
      await Promise.race([
        page.waitForTimeout(dwellMs),
        new Promise((resolve) => {
          const onSig = () => {
            process.off("SIGINT", onSig);
            process.off("SIGTERM", onSig);
            resolve();
          };
          process.on("SIGINT", onSig);
          process.on("SIGTERM", onSig);
        }),
        new Promise((resolve) => {
          const timer = setInterval(() => {
            if (leaveRequested || sessionHooks?.leaveRequested) {
              clearInterval(timer);
              resolve();
            }
          }, 200);
        }),
      ]);
    }
  } finally {
    try {
      await page.evaluate(() => {
        if (typeof window.__jazzScribeCleanup === "function") {
          window.__jazzScribeCleanup();
        }
      });
    } catch {
      // page may already be closed
    }
    const pcmSummary = {};
    for (const [pid, stats] of pcmByParticipant.entries()) {
      pcmSummary[pid] = { frames: stats.frames, bytes: stats.bytes };
    }
    emitEvent({
      type: "meeting_ended",
      detail: {
        mode: "sdk",
        pcmParticipants: Object.keys(pcmSummary).length,
        pcmSummary,
      },
    });
    console.error(
      `PCM summary: participants=${Object.keys(pcmSummary).length} totalFrames=${seq}`,
    );
    writeLine(socket, encodeShutdown());
    await browser.close().catch(() => {});
    await new Promise((resolve) => server.close(resolve));
  }
}
