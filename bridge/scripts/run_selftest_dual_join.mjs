/**
 * Selftest #73: dual-join harness (createRoom + two Playwright contexts + disclosure names).
 * Builds on spike #72 path C. Secrets via env only.
 *
 * Usage (from bridge/):
 *   node scripts/run_selftest_dual_join.mjs
 *
 * Prefer a prebuilt SELFTEST_AUDIO_SPIKE_BUNDLE (portable zip). Do not call npx.
 */
import { spawn } from "node:child_process";
import { access } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function envPresent(name) {
  const v = process.env[name];
  return Boolean(v && v.length > 0);
}

function stage(msg) {
  if (process.env.SELFTEST_STAGE_LOG === "0") return;
  console.error(`stage:${msg}`);
}

function defaultBundlePath() {
  if (process.env.SELFTEST_AUDIO_SPIKE_BUNDLE) {
    return process.env.SELFTEST_AUDIO_SPIKE_BUNDLE;
  }
  const shipped = path.join(__dirname, "selftest_audio_spike_host.esm.js");
  return shipped;
}

async function ensureBundle() {
  const out = defaultBundlePath();
  try {
    await access(out);
    stage(`bundle_ok ${out}`);
    return out;
  } catch {
    throw new Error(
      `Missing selftest host bundle: ${out}. ` +
        "Portable zip must ship bridge/scripts/selftest_audio_spike_host.esm.js " +
        "(Python ensure_spike_bundle builds it before launch; do not use npx).",
    );
  }
}

function collectNames(spike) {
  const names = new Set();
  for (const role of ["speaker", "scribe"]) {
    const parts = spike?.[role]?.participants || [];
    for (const p of parts) {
      if (p?.name) names.add(String(p.name));
    }
    const local = spike?.[role]?.localParticipant?.name;
    if (local) names.add(String(local));
  }
  return [...names];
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

  const bundle = await ensureBundle();
  process.env.SELFTEST_AUDIO_SPIKE_BUNDLE = bundle;
  process.env.SELFTEST_STAGE_LOG = process.env.SELFTEST_STAGE_LOG || "1";
  // Short publish is enough to exercise dual-join + roster; full ASR is #76.
  process.env.SELFTEST_PUBLISH_MS = process.env.SELFTEST_PUBLISH_MS || "4000";
  process.env.SELFTEST_CAPTURE_MS = process.env.SELFTEST_CAPTURE_MS || "8000";

  stage("dual_join_child_start");
  const spikeRunner = path.join(__dirname, "run_selftest_audio_spike.mjs");
  const child = spawn(process.execPath, [spikeRunner], {
    cwd: path.join(__dirname, ".."),
    env: process.env,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (d) => {
    stdout += d.toString("utf8");
  });
  child.stderr.on("data", (d) => {
    const text = d.toString("utf8");
    stderr += text;
    // Forward stage / progress lines so Python can echo them live.
    process.stderr.write(text);
  });
  const code = await new Promise((resolve) => child.on("exit", resolve));
  stage(`dual_join_child_exit code=${code}`);

  let spike = null;
  try {
    spike = JSON.parse(stdout.trim() || "{}");
  } catch {
    // try last JSON line
    for (const line of stdout.split("\n").reverse()) {
      const t = line.trim();
      if (!t.startsWith("{")) continue;
      try {
        spike = JSON.parse(t);
        break;
      } catch {
        /* continue */
      }
    }
  }

  const participants = collectNames(spike || {});
  const hasSpeaker = participants.some((n) => /спикер/i.test(n));
  const hasScribe = participants.some((n) => /протоколист/i.test(n));
  const roomCreated = Boolean(spike?.speaker?.room?.created ?? spike?.room_created);
  // #73 DoD: two disclosure names in roster after createRoom/join — audio energy is #76/#77.
  const ok = hasSpeaker && hasScribe && participants.length >= 2;

  const out = {
    ok,
    mode: "dual-join",
    hypothesis:
      spike?.hypothesis || "C_MediaStreamDestination_setUserAudioInput",
    room_created: roomCreated,
    participants,
    rosterHasSpeaker: hasSpeaker,
    rosterHasScribe: hasScribe,
    separateSessions: true,
    leaveEndConference: true,
    spikeOk: Boolean(spike?.ok),
    metrics: spike?.metrics || null,
    utteranceMarkers: spike?.utteranceMarkers || null,
    captureWavPath: spike?.captureWavPath || null,
    speaker: spike?.speaker || null,
    scribe: spike?.scribe || null,
    env: {
      JAZZ_SDK_KEY: true,
      JAZZ_SDK_KEY_length: process.env.JAZZ_SDK_KEY.length,
    },
    launch: spike?.launch || {
      ignoreMuteAudio: true,
      useFakeDeviceForMediaStream: false,
    },
    stderrTail: stderr.slice(-400) || undefined,
    childExit: code,
    fatal: spike?.fatal || undefined,
  };
  console.log(JSON.stringify(out, null, 2));
  process.exit(ok ? 0 : code === 2 ? 2 : 1);
}

main().catch((e) => {
  console.error(`stage:fatal ${String(e?.message || e).slice(0, 200)}`);
  console.log(
    JSON.stringify({
      ok: false,
      fatal: String(e?.message || e).slice(0, 400),
    }),
  );
  process.exit(1);
});
