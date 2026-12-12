/**
 * Headless Chromium smoke: oscillator → MediaStream → capturer RMS.
 * Covers ScriptProcessor baseline + AudioWorklet path (issue #56).
 *
 * Skips when Chromium is not installed (CI runs `npm ci` without browsers).
 * Launch-option guards in browser_launch.test.mjs still cover the mute fix.
 */
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { createServer } from "node:http";
import { chromium } from "playwright-core";
import {
  PLAYWRIGHT_MUTE_AUDIO_ARG,
  chromiumLaunchOptions,
} from "../src/browser_launch.mjs";
import {
  DEFAULT_GAP_RATIO_THRESHOLD,
  PCM_CAPTURE_WORKLET_SOURCE,
  PCM_CAPTURE_PROCESSOR_NAME,
  PCM_FRAME_SAMPLES,
  gapRatio,
} from "../src/pcm_worklet_core.mjs";

function chromiumBrowserInstalled() {
  try {
    const exe = chromium.executablePath();
    return Boolean(exe && existsSync(exe));
  } catch {
    return false;
  }
}

const BROWSER_SMOKE = chromiumBrowserInstalled();

function buildCaptureHtml({ useWorklet, durationMs = 2500 }) {
  const workletSrc = JSON.stringify(PCM_CAPTURE_WORKLET_SOURCE);
  return `<!doctype html>
<html><body>
<script type="module">
async function run() {
  const useWorklet = ${useWorklet ? "true" : "false"};
  const FRAME = ${PCM_FRAME_SAMPLES};
  const PROCESSOR = ${JSON.stringify(PCM_CAPTURE_PROCESSOR_NAME)};
  const WORKLET_SRC = ${workletSrc};
  const durationMs = ${durationMs};

  const ctx = new AudioContext({ sampleRate: 16000 });
  if (ctx.state === "suspended") await ctx.resume();
  const osc = ctx.createOscillator();
  osc.frequency.value = 440;
  const dest = ctx.createMediaStreamDestination();
  osc.connect(dest);
  osc.start();

  const stream = dest.stream;
  const src = ctx.createMediaStreamSource(stream);
  let maxRms = 0;
  let frames = 0;
  let receivedSamples = 0;
  let backend = "scriptprocessor";
  let tFirst = null;
  let tLast = null;

  const onFloat = (input) => {
    const now = performance.now();
    if (tFirst == null) tFirst = now;
    tLast = now;
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    const rms = Math.sqrt(sum / input.length);
    if (rms > maxRms) maxRms = rms;
    frames += 1;
    receivedSamples += input.length;
  };

  if (useWorklet) {
    const blob = new Blob([WORKLET_SRC], { type: "application/javascript" });
    const url = URL.createObjectURL(blob);
    await ctx.audioWorklet.addModule(url);
    const node = new AudioWorkletNode(ctx, PROCESSOR, {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1],
      processorOptions: { frameSamples: FRAME },
    });
    node.port.onmessage = (ev) => {
      if (ev?.data?.type === "pcm_frame" && ev.data.samples) onFloat(ev.data.samples);
    };
    src.connect(node);
    const g = ctx.createGain();
    g.gain.value = 0;
    node.connect(g);
    g.connect(ctx.destination);
    backend = "worklet";
    await new Promise((r) => setTimeout(r, durationMs));
    // Flush trailing ring so gap_ratio is not dominated by unsent remainder.
    node.port.postMessage({ type: "flush" });
    await new Promise((r) => setTimeout(r, 50));
    try { URL.revokeObjectURL(url); } catch {}
  } else {
    const processor = ctx.createScriptProcessor(FRAME, 1, 1);
    await new Promise((resolve) => {
      const timer = setTimeout(() => resolve(), durationMs);
      processor.onaudioprocess = (e) => {
        onFloat(e.inputBuffer.getChannelData(0));
        if (frames >= 8) {
          clearTimeout(timer);
          resolve();
        }
      };
      src.connect(processor);
      const g = ctx.createGain();
      g.gain.value = 0;
      processor.connect(g);
      g.connect(ctx.destination);
    });
  }

  // Gap from first emitted frame to last (design §6.3), not including addModule latency.
  const elapsedSec =
    tFirst != null && tLast != null
      ? Math.max(0.001, (tLast - tFirst) / 1000)
      : 0.001;
  const expected = ctx.sampleRate * elapsedSec;
  const gap = expected > 0 ? Math.max(0, 1 - receivedSamples / expected) : 0;

  try { osc.stop(); } catch {}
  try { await ctx.close(); } catch {}
  window.__RESULT__ = {
    frames,
    maxRms,
    backend,
    receivedSamples,
    expectedSamples: expected,
    gapRatio: gap,
    ctxSampleRate: ctx.sampleRate,
  };
}
run().catch((e) => {
  window.__RESULT__ = { error: String(e?.message || e), frames: 0, maxRms: 0 };
});
</script>
</body></html>`;
}

async function withPage(html, launchOpts, fn) {
  const server = createServer((req, res) => {
    res.writeHead(200, { "content-type": "text/html; charset=utf-8" });
    res.end(html);
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address();
  const browser = await chromium.launch(launchOpts);
  try {
    const page = await browser.newPage();
    await page.goto(`http://127.0.0.1:${port}/`);
    await page.waitForFunction(() => window.__RESULT__ != null, null, {
      timeout: 20_000,
    });
    return await fn(page);
  } finally {
    await browser.close().catch(() => {});
    await new Promise((r) => server.close(r));
  }
}

test(
  "synthetic MediaStream has energy when --mute-audio is ignored",
  { skip: !BROWSER_SMOKE && "Chromium not installed (CI without browsers)" },
  async () => {
    const result = await withPage(
      buildCaptureHtml({ useWorklet: false }),
      chromiumLaunchOptions({ headless: true }),
      (page) => page.evaluate(() => window.__RESULT__),
    );
    assert.equal(result.error, undefined);
    assert.ok(result.frames >= 8, `expected frames, got ${result.frames}`);
    assert.ok(
      result.maxRms > 0.01,
      `expected audible RMS with unmute launch, got ${result.maxRms}`,
    );
  },
);

test(
  "AudioWorklet capturer has energy and gap_ratio under threshold",
  { skip: !BROWSER_SMOKE && "Chromium not installed (CI without browsers)" },
  async () => {
    const result = await withPage(
      buildCaptureHtml({ useWorklet: true, durationMs: 2200 }),
      chromiumLaunchOptions({ headless: true }),
      (page) => page.evaluate(() => window.__RESULT__),
    );
    assert.equal(result.error, undefined, result.error);
    assert.equal(result.backend, "worklet");
    assert.ok(result.frames >= 1, `expected worklet frames, got ${result.frames}`);
    assert.ok(
      result.maxRms > 0.01,
      `expected audible RMS via AudioWorklet, got ${result.maxRms}`,
    );
    // Recompute with shared helper for consistency with unit tests.
    const ratio = gapRatio(result.receivedSamples, result.expectedSamples);
    assert.ok(
      ratio < DEFAULT_GAP_RATIO_THRESHOLD,
      `gap_ratio ${ratio} >= ${DEFAULT_GAP_RATIO_THRESHOLD} (recv=${result.receivedSamples} exp=${result.expectedSamples})`,
    );
  },
);

test("Playwright headless defaults still list --mute-audio (documented root cause)", async () => {
  // Local MediaStreamDestination may still have energy under --mute-audio;
  // remote WebRTC tracks in live #4 were silent until we ignored this default.
  // Keep the regression guard on launch options, not on synthetic mute behavior.
  const opts = chromiumLaunchOptions({ headless: true });
  assert.ok(opts.ignoreDefaultArgs.includes(PLAYWRIGHT_MUTE_AUDIO_ARG));
});
