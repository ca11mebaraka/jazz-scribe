/**
 * Spike #72: dual headless Chromium probe — speaker publishes WebAudio
 * MediaStreamDestination via setUserAudioInput; scribe measures remote PCM.
 * Secrets via env only — never logged.
 *
 * Usage (from bridge/):
 *   npx esbuild scripts/selftest_audio_spike_host.mjs --bundle --format=esm \
 *     --platform=browser --outfile=/tmp/selftest_audio_spike_host.esm.js \
 *     --log-override:direct-eval=silent
 *   node scripts/run_selftest_audio_spike.mjs
 */
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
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

function scrub(obj) {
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
      key.includes("authorization") ||
      key === "conferenceid" ||
      key === "roomid"
    ) {
      // Keep presence/length only for room ids; never values.
      if (key === "conferenceid" || key === "roomid") {
        out[`${k}Present`] = Boolean(v);
        out[`${k}Length`] = typeof v === "string" ? v.length : null;
      }
      continue;
    }
    out[k] = scrub(v);
  }
  return out;
}

async function loadPlaylist(origin) {
  const raw = process.env.SELFTEST_PLAYLIST_JSON || "";
  if (!raw) return null;
  let items;
  try {
    items = JSON.parse(raw);
  } catch {
    const text = await readFile(raw, "utf8");
    items = JSON.parse(text);
  }
  if (!Array.isArray(items) || !items.length) return null;
  return items.map((it) => ({
    id: String(it.id),
    speaker: it.speaker || null,
    pauseMsAfter: Number(it.pause_ms_after || it.pauseMsAfter || 0),
    url: `${origin}/audio/${encodeURIComponent(it.file || `${it.id}.wav`)}`,
  }));
}

async function startServer(bundleJs) {
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>selftest-audio-spike</title></head>
<body><p id="s">loading</p>
<script type="module" src="/bundle.js"></script>
</body></html>`;
  const audioDir = process.env.SELFTEST_AUDIO_DIR || "";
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
    if (audioDir && req.url?.startsWith("/audio/")) {
      const name = decodeURIComponent(req.url.slice("/audio/".length));
      const root = path.resolve(audioDir);
      const filePath = path.resolve(root, name);
      if (filePath !== root && !filePath.startsWith(root + path.sep)) {
        res.writeHead(403);
        res.end("forbidden");
        return;
      }
      readFile(filePath)
        .then((buf) => {
          res.writeHead(200, { "content-type": "audio/wav" });
          res.end(buf);
        })
        .catch(() => {
          res.writeHead(404);
          res.end("missing wav");
        });
      return;
    }
    res.writeHead(404);
    res.end("not found");
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address();
  return { server, origin: `http://127.0.0.1:${port}` };
}

async function openPage(browser, origin, label) {
  const context = await browser.newContext({
    permissions: ["microphone", "camera"],
    bypassCSP: true,
  });
  const page = await context.newPage();
  page.on("pageerror", (err) => {
    console.error(
      `pageerror[${label}]:`,
      String(err?.message || err).slice(0, 300),
    );
  });
  await page.exposeFunction("selftestGetSdkKey", () => process.env.JAZZ_SDK_KEY);
  await page.goto(origin, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(
    () => window.__selftestAudioSpikeReady === true,
    null,
    { timeout: 60000 },
  );
  return { context, page };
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

  const roomHint = resolveRoom();
  const bundlePath =
    process.env.SELFTEST_AUDIO_SPIKE_BUNDLE ||
    "/tmp/selftest_audio_spike_host.esm.js";
  const bundleJs = await readFile(bundlePath, "utf8");
  const { server, origin } = await startServer(bundleJs);
  const playlist = await loadPlaylist(origin);

  const launch = chromiumLaunchOptions({ headless: true });
  if (!process.env.PLAYWRIGHT_CHROMIUM) {
    launch.executablePath =
      process.env.CHROME_PATH || "/usr/local/bin/google-chrome";
  }
  // Optional: speaker-only fake-device fallback (NOT default; not on scribe).
  const speakerFakeDevice =
    process.env.SELFTEST_SPEAKER_FAKE_DEVICE === "1";

  const browser = await chromium.launch(launch);
  let speakerPage;
  let scribePage;
  let speakerCtx;
  let scribeCtx;
  let result = { ok: false };

  try {
    ({ context: speakerCtx, page: speakerPage } = await openPage(
      browser,
      origin,
      "speaker",
    ));
    ({ context: scribeCtx, page: scribePage } = await openPage(
      browser,
      origin,
      "scribe",
    ));

    // If testing fake-device path separately, reopen speaker with extra arg —
    // default path is MediaStreamDestination without fake-device.
    if (speakerFakeDevice) {
      await speakerCtx.close();
      const fakeLaunch = {
        ...launch,
        args: [
          ...(launch.args || []),
          "--use-fake-device-for-media-stream",
        ],
      };
      // Reuse same browser; fake device is a Chromium flag at process level —
      // document limitation: cannot mix per-context. Flag env only for docs.
      void fakeLaunch;
      ({ context: speakerCtx, page: speakerPage } = await openPage(
        browser,
        origin,
        "speaker",
      ));
      result.speakerFakeDeviceNote =
        "SELFTEST_SPEAKER_FAKE_DEVICE=1 requested but Chromium fake-device is process-wide; default MediaStreamDestination path used. Use separate browser process for A-fallback.";
    }

    const publishMs = Number(process.env.SELFTEST_PUBLISH_MS || 12000);
    // Capture window must cover join + full playlist (or tone publish).
    const playlistMs = Number(process.env.SELFTEST_PLAYLIST_MS || 0);
    const captureMs = Number(
      process.env.SELFTEST_CAPTURE_MS ||
        (playlistMs > 0 ? playlistMs + 15000 : 16000),
    );

    // Start speaker: createRoom (if needed) + publish tone or corpus playlist.
    const speakerPromise = speakerPage.evaluate(
      async ({
        serverUrl,
        conferenceId,
        password,
        publishMs,
        playlist,
        displayName,
        prePlaySettleMs,
      }) => {
        const sdkKey = await window.selftestGetSdkKey();
        return window.__selftestSpeakerRun({
          serverUrl,
          conferenceId,
          password,
          sdkKey,
          displayName: displayName || "Спикер (самотест)",
          publishMs,
          frequency: 440,
          gainValue: 0.35,
          playlist,
          prePlaySettleMs,
        });
      },
      {
        serverUrl: roomHint.serverUrl,
        conferenceId: roomHint.conferenceId,
        password: roomHint.password,
        publishMs,
        playlist,
        displayName: process.env.SELFTEST_SPEAKER_NAME || "Спикер (самотест)",
        prePlaySettleMs: Number(process.env.SELFTEST_PRE_PLAY_SETTLE_MS || 5000),
      },
    );

    // Poll speaker room credentials once createRoom finishes (before full publish).
    let roomCreds = null;
    const credDeadline = Date.now() + 60000;
    while (Date.now() < credDeadline) {
      roomCreds = await speakerPage.evaluate(() => {
        const phases = window.__selftestLastPhases;
        // Expose mid-run via temporary global when room object appears.
        return window.__selftestSpeakerRoomCreds || null;
      });
      // Fallback: wait a bit then check if speaker evaluate partially progressed —
      // host sets out.room only at end of create; patch: read from page after join.
      // Instead, wait for createRoom_ok by injecting early expose in host.
      roomCreds = await speakerPage.evaluate(() => window.__selftestRoomBridge || null);
      if (roomCreds?.conferenceId) break;
      await new Promise((r) => setTimeout(r, 250));
    }

    // The host currently returns room only at end — patch mid-run bridge below
    // by reading after a short delay from speaker's internal assignment.
    // Prefer: wait until speaker has assigned window bridge (we add in host).
    // If bridge missing, await full speaker then start scribe late (still ok).
    if (!roomCreds?.conferenceId) {
      // Wait for speaker join phase via exposed bridge (set in host after ensureRoom).
      const joinDeadline = Date.now() + 90000;
      while (Date.now() < joinDeadline) {
        roomCreds = await speakerPage
          .evaluate(() => window.__selftestRoomBridge || null)
          .catch(() => null);
        if (roomCreds?.conferenceId) break;
        const speakerDone = await speakerPage
          .evaluate(() => window.__selftestSpeakerDone || false)
          .catch(() => false);
        if (speakerDone) break;
        await new Promise((r) => setTimeout(r, 300));
      }
    }

    let speakerResult;
    let scribeResult = null;

    if (roomCreds?.conferenceId) {
      // Scribe joins while speaker is still publishing.
      scribeResult = await scribePage.evaluate(
        async ({ serverUrl, conferenceId, password, captureMs }) => {
          const sdkKey = await window.selftestGetSdkKey();
          return window.__selftestScribeRun({
            serverUrl,
            conferenceId,
            password: password || "",
            sdkKey,
            displayName: "Протоколист (запись)",
            captureMs,
          });
        },
        {
          serverUrl: roomHint.serverUrl,
          conferenceId: roomCreds.conferenceId,
          password: roomCreds.password || "",
          captureMs,
        },
      );
      speakerResult = await speakerPromise;
    } else {
      // Room bridge never appeared — await speaker, then try late scribe.
      speakerResult = await speakerPromise;
      const lateId = speakerResult?.room?.conferenceId;
      const latePw = speakerResult?.room?.password || "";
      if (lateId) {
        scribeResult = await scribePage.evaluate(
          async ({ serverUrl, conferenceId, password, captureMs }) => {
            const sdkKey = await window.selftestGetSdkKey();
            return window.__selftestScribeRun({
              serverUrl,
              conferenceId,
              password: password || "",
              sdkKey,
              displayName: "Протоколист (запись)",
              captureMs,
            });
          },
          {
            serverUrl: roomHint.serverUrl,
            conferenceId: lateId,
            password: latePw,
            captureMs,
          },
        );
      } else {
        scribeResult = {
          ok: false,
          errors: [{ phase: "no_room", message: "speaker did not create room" }],
        };
      }
    }

    // Leave: scribe first (no end), then speaker ends conference.
    try {
      await scribePage.evaluate(() => window.__selftestScribeLeave({ endConference: false }));
    } catch (_) {}
    try {
      await speakerPage.evaluate(() =>
        window.__selftestSpeakerLeave({ endConference: true }),
      );
    } catch (_) {}

    const remoteMax = Math.max(
      0,
      ...(scribeResult?.remote || []).map((r) => r.maxRms || 0),
    );
    const latencySamples = (scribeResult?.remote || [])
      .map((r) => r.latencyToFirstEnergyMs)
      .filter((v) => typeof v === "number");
    const go =
      Boolean(speakerResult?.ok) &&
      Boolean(scribeResult?.ok) &&
      Boolean(scribeResult?.remoteEnergyOk) &&
      remoteMax > 0.01;

    // Persist remote capture WAV outside JSON (base64 is huge).
    let captureWavPath = null;
    const wavB64 = scribeResult?.captureWavBase64 || null;
    if (wavB64 && process.env.SELFTEST_CAPTURE_WAV) {
      captureWavPath = process.env.SELFTEST_CAPTURE_WAV;
      await writeFile(captureWavPath, Buffer.from(wavB64, "base64"));
    }
    if (scribeResult) {
      delete scribeResult.captureWavBase64;
      for (const r of scribeResult.remote || []) {
        delete r.wavBase64;
      }
    }

    result = {
      ok: go,
      verdict: go ? "yes" : speakerResult?.ok && scribeResult?.ok ? "partial" : "no",
      hypothesis: playlist?.length
        ? "C_MediaStreamDestination_playlist_setUserAudioInput"
        : "C_MediaStreamDestination_setUserAudioInput",
      speaker: scrub(speakerResult),
      scribe: scrub(scribeResult),
      captureWavPath,
      utteranceMarkers: speakerResult?.publish?.utteranceMarkers || null,
      metrics: {
        speakerLocalMaxRms: speakerResult?.publish?.localMaxRms ?? null,
        remoteMaxRms: remoteMax || null,
        remoteTracks: (scribeResult?.remote || []).length,
        latencyToFirstEnergyMs: latencySamples[0] ?? null,
        rosterSpeakerSeen: Boolean(scribeResult?.rosterHasSpeaker),
        echoLocalMuted: scribeResult?.echo?.localAudioMuted ?? null,
        publishMs: speakerResult?.publish?.publishMs ?? publishMs,
        captureMs,
        playlistItems: playlist?.length || 0,
        captureSampleCount: scribeResult?.captureSampleCount || 0,
      },
      env: {
        JAZZ_SDK_KEY: true,
        JAZZ_SDK_KEY_length: process.env.JAZZ_SDK_KEY.length,
        roomProvided: Boolean(roomHint.conferenceId),
        serverUrl: roomHint.serverUrl,
        speakerFakeDeviceEnv: speakerFakeDevice,
      },
      launch: {
        ignoreMuteAudio: true,
        useFakeDeviceForMediaStream: false,
        useFakeUiForMediaStream: true,
        autoplayNoGesture: true,
      },
    };
  } catch (e) {
    result = {
      ok: false,
      verdict: "no",
      fatal: String(e?.message || e).slice(0, 400),
    };
  } finally {
    try {
      await speakerCtx?.close();
    } catch (_) {}
    try {
      await scribeCtx?.close();
    } catch (_) {}
    try {
      await browser.close();
    } catch (_) {}
    try {
      server.close();
    } catch (_) {}
  }

  console.log(JSON.stringify(result, null, 2));
  process.exit(result.ok ? 0 : 1);
}

main().catch((e) => {
  console.log(
    JSON.stringify({
      ok: false,
      verdict: "no",
      fatal: String(e?.message || e).slice(0, 400),
    }),
  );
  process.exit(1);
});
