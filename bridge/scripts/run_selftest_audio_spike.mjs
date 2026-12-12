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
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright-core";
import { chromiumLaunchOptions } from "../src/browser_launch.mjs";
import { parseRoomUrl, resolveRoomPassword } from "../src/psw_codec.mjs";

function envPresent(name) {
  const v = process.env[name];
  return Boolean(v && v.length > 0);
}

function stage(msg) {
  if (process.env.SELFTEST_STAGE_LOG === "0") return;
  const line = `stage:${msg}`;
  console.error(line);
}

function withTimeout(promise, ms, label, onTimeout) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      Promise.resolve()
        .then(() => (typeof onTimeout === "function" ? onTimeout() : undefined))
        .catch(() => {});
      reject(new Error(`timeout after ${ms}ms: ${label}`));
    }, ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

async function forceCloseBrowser(browser, contexts = []) {
  stage("force_close_pages");
  const closer = (async () => {
    for (const ctx of contexts) {
      try {
        await ctx?.close();
      } catch {
        /* ignore */
      }
    }
    try {
      await browser?.close();
    } catch {
      /* ignore */
    }
  })();
  try {
    await withTimeout(closer, 15000, "force_close_browser");
  } catch {
    stage("force_close_pages_timeout");
  }
}

/**
 * Write result JSON to SELFTEST_RESULT_JSON (if set) and stdout, then flush.
 * Called before leave/close so a hung teardown cannot starve the parent of a
 * parseable result (v0.1.15 customer: empty stdout_tail after same_room).
 */
async function emitSpikeResult(result) {
  const payload = JSON.stringify(result, null, 2);
  const outPath = (process.env.SELFTEST_RESULT_JSON || "").trim();
  if (outPath) {
    stage("result_file_write");
    try {
      await mkdir(path.dirname(outPath), { recursive: true });
      await writeFile(outPath, `${payload}\n`, "utf8");
      stage(`result_file_ok ${outPath}`);
    } catch (e) {
      stage(`result_file_error ${String(e?.message || e).slice(0, 120)}`);
    }
  }
  stage("emit_json");
  try {
    console.log(payload);
    if (typeof process.stdout?.write === "function") {
      // Ensure the pipe delivers before leave/close can block the event loop.
      await new Promise((resolve) => {
        process.stdout.write("", () => resolve());
      });
    }
  } catch (e) {
    stage(`emit_json_error ${String(e?.message || e).slice(0, 120)}`);
    console.log(
      JSON.stringify({
        ok: false,
        fatal: `emit_json failed: ${String(e?.message || e).slice(0, 200)}`,
      }),
    );
  }
}

function resolveChromiumExecutable() {
  const fromEnv =
    process.env.PLAYWRIGHT_CHROMIUM ||
    process.env.CHROME_PATH ||
    process.env.PLAYWRIGHT_CHROME_EXECUTABLE_PATH ||
    "";
  if (fromEnv && fromEnv.trim()) {
    return fromEnv.trim();
  }
  try {
    const resolved = chromium.executablePath();
    if (resolved) return resolved;
  } catch {
    /* fall through */
  }
  return "";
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
  stage(`page_goto:${label}`);
  await page.goto(origin, { waitUntil: "domcontentloaded", timeout: 60000 });
  stage(`page_wait_ready:${label}`);
  await page.waitForFunction(
    () => window.__selftestAudioSpikeReady === true,
    null,
    { timeout: 60000 },
  );
  stage(`page_ready:${label}`);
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

  // Hard ceiling so open handles / hung leave cannot keep the process alive.
  const hardMs = Number(process.env.SELFTEST_HARD_EXIT_MS || 300000);
  const hardExit = setTimeout(() => {
    stage(`hard_exit_watchdog after ${hardMs}ms`);
    process.exit(1);
  }, hardMs);
  hardExit.unref?.();

  // Selftest must never inherit live-bridge 15m dwell (sdk_session.mjs).
  // This harness uses publishMs/captureMs only — not JAZZ_BRIDGE_DWELL_MS.
  const inheritedDwell = process.env.JAZZ_BRIDGE_DWELL_MS;
  process.env.JAZZ_BRIDGE_DWELL_MS = process.env.SELFTEST_BRIDGE_DWELL_MS || "1";
  stage(
    `selftest_mode dual-join (not sdk_session); cleared_dwell was=${inheritedDwell || "unset"} now=${process.env.JAZZ_BRIDGE_DWELL_MS}`,
  );

  const roomHint = resolveRoom();
  const bundlePath =
    process.env.SELFTEST_AUDIO_SPIKE_BUNDLE ||
    "/tmp/selftest_audio_spike_host.esm.js";
  const bundleJs = await readFile(bundlePath, "utf8");
  const { server, origin } = await startServer(bundleJs);
  const playlist = await loadPlaylist(origin);

  const launch = chromiumLaunchOptions({ headless: true });
  const exePath = resolveChromiumExecutable();
  if (exePath) {
    launch.executablePath = exePath;
  } else {
    throw new Error(
      "Chromium executable not found. Set PLAYWRIGHT_CHROMIUM / CHROME_PATH, " +
        "or install via playwright-core cli into PLAYWRIGHT_BROWSERS_PATH " +
        "(portable: runtime\\browser).",
    );
  }
  stage(`browser_launch exe=${exePath}`);
  // Optional: speaker-only fake-device fallback (NOT default; not on scribe).
  const speakerFakeDevice =
    process.env.SELFTEST_SPEAKER_FAKE_DEVICE === "1";

  let browser = null;
  let speakerPage;
  let scribePage;
  let speakerCtx;
  let scribeCtx;
  let result = { ok: false };
  const onStageTimeout = () => forceCloseBrowser(browser, [speakerCtx, scribeCtx]);

  try {
    // Keep launch inside try/finally so a timed-out launch still closes Chromium
    // if the abandoned promise resolves after the timer wins.
    const launchPromise = chromium.launch(launch);
    browser = await withTimeout(
      launchPromise,
      Number(process.env.SELFTEST_BROWSER_LAUNCH_MS || 60000),
      "chromium.launch",
      async () => {
        const late = await launchPromise.catch(() => null);
        if (late) await forceCloseBrowser(late, []);
      },
    );
    stage("browser_launched");

    ({ context: speakerCtx, page: speakerPage } = await withTimeout(
      openPage(browser, origin, "speaker"),
      Number(process.env.SELFTEST_PAGE_READY_MS || 90000),
      "openPage speaker",
      onStageTimeout,
    ));
    ({ context: scribeCtx, page: scribePage } = await withTimeout(
      openPage(browser, origin, "scribe"),
      Number(process.env.SELFTEST_PAGE_READY_MS || 90000),
      "openPage scribe",
      onStageTimeout,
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

    // Must cover create_room poll windows (60s + 90s) plus publish/capture.
    const speakerEvalMs = Number(
      process.env.SELFTEST_SPEAKER_EVAL_MS ||
        Math.max(180000, publishMs + captureMs + 90000),
    );
    const scribeEvalMs = Number(
      process.env.SELFTEST_SCRIBE_EVAL_MS || Math.max(90000, captureMs + 45000),
    );

    // Start speaker without wrapping timeout yet — avoid unhandledRejection while
    // we poll for room credentials (timeout applies only when we await).
    stage("join_speaker_start");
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
    // Swallow early rejection only so poll loop does not trip unhandledRejection;
    // the same promise is awaited (with timeout) below.
    speakerPromise.catch(() => {});

    // Poll speaker room credentials once createRoom finishes (before full publish).
    let roomCreds = null;
    const credDeadline = Date.now() + 60000;
    stage("create_room_wait");
    while (Date.now() < credDeadline) {
      roomCreds = await speakerPage
        .evaluate(() => window.__selftestRoomBridge || null)
        .catch(() => null);
      if (roomCreds?.conferenceId) {
        stage(`create_room_ok id_len=${String(roomCreds.conferenceId).length}`);
        break;
      }
      await new Promise((r) => setTimeout(r, 250));
    }

    if (!roomCreds?.conferenceId) {
      // Wait for speaker join phase via exposed bridge (set in host after ensureRoom).
      const joinDeadline = Date.now() + 90000;
      stage("create_room_wait_extended");
      while (Date.now() < joinDeadline) {
        roomCreds = await speakerPage
          .evaluate(() => window.__selftestRoomBridge || null)
          .catch(() => null);
        if (roomCreds?.conferenceId) {
          stage(`create_room_ok id_len=${String(roomCreds.conferenceId).length}`);
          break;
        }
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
      stage("join_scribe_start");
      scribeResult = await withTimeout(
        scribePage.evaluate(
          async ({ serverUrl, conferenceId, password, captureMs, pcmCapturer }) => {
            const sdkKey = await window.selftestGetSdkKey();
            return window.__selftestScribeRun({
              serverUrl,
              conferenceId,
              password: password || "",
              sdkKey,
              displayName: "Протоколист (запись)",
              captureMs,
              pcmCapturer,
            });
          },
          {
            serverUrl: roomHint.serverUrl,
            conferenceId: roomCreds.conferenceId,
            password: roomCreds.password || "",
            captureMs,
            pcmCapturer: process.env.JAZZ_PCM_CAPTURER || "auto",
          },
        ),
        scribeEvalMs,
        "scribe evaluate (join/capture)",
        onStageTimeout,
      );
      stage("join_scribe_done");
      stage("audio_inject_wait_speaker");
      speakerResult = await withTimeout(
        speakerPromise,
        speakerEvalMs,
        "speaker evaluate (createRoom/join/publish)",
        onStageTimeout,
      );
      stage("audio_inject_done");
      stage(
        `same_room check speaker_ok=${Boolean(speakerResult?.ok)} scribe_ok=${Boolean(scribeResult?.ok)} remote_tracks=${(scribeResult?.remote || []).length}`,
      );
    } else {
      // Room bridge never appeared — await speaker, then try late scribe.
      stage("create_room_missing_await_speaker");
      speakerResult = await withTimeout(
        speakerPromise,
        speakerEvalMs,
        "speaker evaluate (createRoom/join/publish)",
        onStageTimeout,
      );
      stage("audio_inject_done");
      const lateId = speakerResult?.room?.conferenceId;
      const latePw = speakerResult?.room?.password || "";
      if (lateId) {
        stage("join_scribe_late");
        scribeResult = await withTimeout(
          scribePage.evaluate(
            async ({ serverUrl, conferenceId, password, captureMs, pcmCapturer }) => {
              const sdkKey = await window.selftestGetSdkKey();
              return window.__selftestScribeRun({
                serverUrl,
                conferenceId,
                password: password || "",
                sdkKey,
                displayName: "Протоколист (запись)",
                captureMs,
                pcmCapturer,
              });
            },
            {
              serverUrl: roomHint.serverUrl,
              conferenceId: lateId,
              password: latePw,
              captureMs,
              pcmCapturer: process.env.JAZZ_PCM_CAPTURER || "auto",
            },
          ),
          scribeEvalMs,
          "scribe evaluate late (join/capture)",
          onStageTimeout,
        );
        stage("join_scribe_done");
      } else {
        scribeResult = {
          ok: false,
          errors: [{ phase: "no_room", message: "speaker did not create room" }],
        };
      }
    }

    // Capture metrics / WAV / JSON *before* leave/close. Customer v0.1.15 hung
    // right after same_room (leave or stderr pipe stall); Python saw empty
    // stdout and wrote only a timeout envelope. Emitting early lets the parent
    // finish without waiting for Chromium teardown.
    stage("pcm_collect");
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
      stage("pcm_write_wav");
      await writeFile(captureWavPath, Buffer.from(wavB64, "base64"));
    }
    if (scribeResult) {
      delete scribeResult.captureWavBase64;
      for (const r of scribeResult.remote || []) {
        delete r.wavBase64;
      }
    }
    stage("pcm_collect_done");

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
      emittedBeforeLeave: true,
    };

    await emitSpikeResult(result);

    // Leave: scribe first (no end), then speaker ends conference — bounded.
    stage("leave_scribe");
    await withTimeout(
      scribePage.evaluate(() =>
        window.__selftestScribeLeave({ endConference: false }),
      ),
      15000,
      "leave_scribe",
    ).catch(() => stage("leave_scribe_skip"));
    stage("leave_speaker");
    await withTimeout(
      speakerPage.evaluate(() =>
        window.__selftestSpeakerLeave({ endConference: true }),
      ),
      15000,
      "leave_speaker",
    ).catch(() => stage("leave_speaker_skip"));
  } catch (e) {
    stage(`fatal ${String(e?.message || e).slice(0, 200)}`);
    result = {
      ok: false,
      verdict: "no",
      fatal: String(e?.message || e).slice(0, 400),
      mode: "selftest-dual-join",
    };
    await emitSpikeResult(result).catch(() => {});
  } finally {
    stage("close");
    await forceCloseBrowser(browser, [speakerCtx, scribeCtx]);
    try {
      server.close();
    } catch (_) {}
    stage("close_done");
  }

  // If emit already ran before leave, skip duplicate stdout (parent parses once).
  if (!result?.emittedBeforeLeave) {
    await emitSpikeResult(result);
  } else {
    stage("emit_json_skip_already_emitted");
  }
  stage(`exit code=${result.ok ? 0 : 1}`);
  process.exit(result.ok ? 0 : 1);
}

main().catch((e) => {
  console.error(`stage:fatal ${String(e?.message || e).slice(0, 200)}`);
  try {
    console.log(
      JSON.stringify({
        ok: false,
        verdict: "no",
        fatal: String(e?.message || e).slice(0, 400),
      }),
    );
  } catch {
    /* ignore */
  }
  process.exit(1);
});
