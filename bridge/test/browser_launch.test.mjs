import assert from "node:assert/strict";
import { test } from "node:test";
import {
  PLAYWRIGHT_MUTE_AUDIO_ARG,
  argvAllowsAudioCapture,
  chromiumLaunchOptions,
} from "../src/browser_launch.mjs";

test("chromiumLaunchOptions ignores Playwright --mute-audio default", () => {
  const opts = chromiumLaunchOptions({ headless: true });
  assert.deepEqual(opts.ignoreDefaultArgs, [PLAYWRIGHT_MUTE_AUDIO_ARG]);
  assert.equal(opts.headless, true);
  assert.ok(opts.args.includes("--autoplay-policy=no-user-gesture-required"));
  assert.ok(!opts.args.includes("--use-fake-device-for-media-stream"));
  assert.ok(!opts.args.includes(PLAYWRIGHT_MUTE_AUDIO_ARG));
});

test("argvAllowsAudioCapture rejects muted Chromium argv", () => {
  assert.equal(argvAllowsAudioCapture(["--headless", "--mute-audio"]), false);
  assert.equal(argvAllowsAudioCapture(["--headless"]), true);
});
