import assert from "node:assert/strict";
import { test } from "node:test";
import {
  PLAYWRIGHT_MUTE_AUDIO_ARG,
  argvAllowsAudioCapture,
  chromiumLaunchOptions,
} from "../src/browser_launch.mjs";
import { browserJoinConfigFromEnv } from "../src/sdk_session.mjs";

test("chromiumLaunchOptions ignores Playwright --mute-audio default", () => {
  const opts = chromiumLaunchOptions({ headless: true });
  assert.deepEqual(opts.ignoreDefaultArgs, [PLAYWRIGHT_MUTE_AUDIO_ARG]);
  assert.equal(opts.headless, true);
  assert.ok(opts.args.includes("--autoplay-policy=no-user-gesture-required"));
  assert.ok(!opts.args.includes("--use-fake-device-for-media-stream"));
  assert.ok(!opts.args.includes(PLAYWRIGHT_MUTE_AUDIO_ARG));
  assert.ok(!opts.args.includes("--renderer-process-limit=2"));
});

test("chromiumLaunchOptions adds low-memory args only when env set", () => {
  const prev = process.env.JAZZ_CHROMIUM_LOW_MEMORY;
  process.env.JAZZ_CHROMIUM_LOW_MEMORY = "1";
  try {
    const opts = chromiumLaunchOptions({ headless: true });
    assert.ok(opts.args.includes("--renderer-process-limit=2"));
    assert.ok(opts.args.includes("--disable-extensions"));
  } finally {
    if (prev === undefined) delete process.env.JAZZ_CHROMIUM_LOW_MEMORY;
    else process.env.JAZZ_CHROMIUM_LOW_MEMORY = prev;
  }
});

test("argvAllowsAudioCapture rejects muted Chromium argv", () => {
  assert.equal(argvAllowsAudioCapture(["--headless", "--mute-audio"]), false);
  assert.equal(argvAllowsAudioCapture(["--headless"]), true);
});

test("browserJoinConfigFromEnv excludes secrets from page evaluate args", () => {
  process.env.JAZZ_ROOM_ID = "room-42";
  process.env.JAZZ_ROOM_PASSWORD = "super-secret";
  process.env.JAZZ_SERVER_URL = "https://salutejazz.ru";
  process.env.JAZZ_BOT_NAME = "Протоколист (запись)";
  process.env.JAZZ_SDK_KEY = "sdk-secret";

  const cfg = browserJoinConfigFromEnv();

  assert.deepEqual(cfg.publicConfig, {
    conferenceId: "room-42",
    serverUrl: "https://salutejazz.ru",
    displayName: "Протоколист (запись)",
  });
  assert.deepEqual(cfg.secretConfig, {
    password: "super-secret",
    sdkKey: "sdk-secret",
  });
  assert.equal("password" in cfg.publicConfig, false);
  assert.equal("sdkKey" in cfg.publicConfig, false);
});
