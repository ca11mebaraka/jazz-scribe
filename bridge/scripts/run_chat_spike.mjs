/**
 * Spike #62: probe SaluteJazz chat via chatPlugin (headless Chromium).
 * Secrets via env only — never logged. Creates a temporary conference if
 * JAZZ_ROOM_ID / JAZZ_ROOM_URL are absent (needs JAZZ_SDK_KEY).
 *
 * Usage (from bridge/): node scripts/run_chat_spike.mjs
 */
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright-core";
import { chromiumLaunchOptions } from "../src/browser_launch.mjs";
import { parseRoomUrl, resolveRoomPassword } from "../src/psw_codec.mjs";

function envPresent(name) {
  const v = process.env[name];
  return Boolean(v && v.length > 0);
}

function resolveRoom() {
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

async function startServer(bundleJs) {
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>chat-spike</title></head>
<body><p id="s">loading</p>
<script type="module" src="/bundle.js"></script>
</body></html>`;
  const server = createServer((req, res) => {
    if (req.url === "/" || req.url === "/index.html") {
      res.writeHead(200, { "content-type": "text/html; charset=utf-8" });
      res.end(html);
      return;
    }
    if (req.url === "/bundle.js") {
      res.writeHead(200, {
        "content-type": "application/javascript; charset=utf-8",
      });
      res.end(bundleJs);
      return;
    }
    res.writeHead(404);
    res.end("not found");
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address();
  return { server, origin: `http://127.0.0.1:${port}` };
}

async function main() {
  if (!envPresent("JAZZ_SDK_KEY")) {
    console.log(
      JSON.stringify({
        ok: false,
        missing: ["JAZZ_SDK_KEY"],
        note: "Set Cursor Secrets / env; do not paste in chat.",
      }),
    );
    process.exit(2);
  }

  const room = resolveRoom();
  const bundlePath =
    process.env.CHAT_SPIKE_BUNDLE || "/tmp/chat_spike_host.esm.js";
  const bundleJs = await readFile(bundlePath, "utf8");
  const { server, origin } = await startServer(bundleJs);

  const launch = chromiumLaunchOptions({ headless: true });
  // Prefer system Chrome when Playwright browser cache is absent (cloud agents).
  if (!process.env.PLAYWRIGHT_CHROMIUM) {
    launch.executablePath =
      process.env.CHROME_PATH || "/usr/local/bin/google-chrome";
  }
  const browser = await chromium.launch(launch);
  const context = await browser.newContext({
    permissions: ["microphone", "camera"],
    bypassCSP: true,
  });
  const page = await context.newPage();
  page.on("pageerror", (err) => {
    console.error("pageerror:", String(err?.message || err).slice(0, 300));
  });

  await page.exposeFunction("chatSpikeGetSdkKey", () => process.env.JAZZ_SDK_KEY);
  await page.exposeFunction(
    "chatSpikeGetRoomPassword",
    () => room.password || "",
  );

  await page.goto(origin, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => typeof window.__chatSpikeRun === 'function', { timeout: 30000 });

  const result = await page.evaluate(
    async ({ serverUrl, conferenceId, displayName }) => {
      const sdkKey = await window.chatSpikeGetSdkKey();
      const password = await window.chatSpikeGetRoomPassword();
      return window.__chatSpikeRun({
        serverUrl,
        conferenceId,
        password,
        displayName,
        sdkKey,
      });
    },
    {
      serverUrl: room.serverUrl,
      conferenceId: room.conferenceId,
      displayName: process.env.JAZZ_BOT_NAME || "Протоколист (запись)",
    },
  );

  // Drop only clearly secret-ish keys if they ever appear in the payload.
  const scrub = (obj) => {
    if (!obj || typeof obj !== "object") return obj;
    if (Array.isArray(obj)) return obj.map(scrub);
    const out = {};
    for (const [k, v] of Object.entries(obj)) {
      const key = k.toLowerCase();
      if (
        key.includes("password") ||
        key.includes("token") ||
        key.includes("sdkkey") ||
        key.includes("sdk_key") ||
        key.includes("secret") ||
        key.includes("authorization")
      ) {
        continue;
      }
      out[k] = scrub(v);
    }
    return out;
  };

  console.log(
    JSON.stringify(
      {
        ...scrub(result),
        env: {
          JAZZ_SDK_KEY: true,
          JAZZ_SDK_KEY_length: process.env.JAZZ_SDK_KEY.length,
          roomProvided: Boolean(room.conferenceId),
          serverUrl: room.serverUrl,
        },
      },
      null,
      2,
    ),
  );

  await browser.close();
  server.close();
  process.exit(result?.ok ? 0 : 1);
}

main().catch((e) => {
  console.log(
    JSON.stringify({
      ok: false,
      fatal: String(e?.message || e).slice(0, 400),
    }),
  );
  process.exit(1);
});
