/**
 * Chromium launch options for the SaluteJazz bridge.
 *
 * Playwright headless defaults include `--mute-audio`, which keeps WebRTC
 * MediaStreams attached but yields silent PCM (maxRms=0) in AudioContext.
 */

export const PLAYWRIGHT_MUTE_AUDIO_ARG = "--mute-audio";

/**
 * @param {{ headless?: boolean }} [options]
 * @returns {import('playwright-core').LaunchOptions}
 */
export function chromiumLaunchOptions(options = {}) {
  const headless = options.headless !== false;
  return {
    headless,
    // Keep Playwright defaults except audio mute — required for remote PCM.
    ignoreDefaultArgs: [PLAYWRIGHT_MUTE_AUDIO_ARG],
    args: [
      // SaluteJazz API CORS: localhost origin is not allowlisted.
      "--disable-web-security",
      "--disable-features=IsolateOrigins,site-per-process,WebRtcHideLocalIpsWithMdns",
      // Auto-grant getUserMedia prompts if the SDK probes local devices.
      "--use-fake-ui-for-media-stream",
      "--autoplay-policy=no-user-gesture-required",
      // Do NOT pass --use-fake-device-for-media-stream: it can interfere with
      // real remote WebRTC tracks in some Chromium builds.
    ],
  };
}

/**
 * True when a resolved Chromium argv would leave audio unmuted for capture.
 * @param {string[]} argv
 */
export function argvAllowsAudioCapture(argv) {
  return !argv.includes(PLAYWRIGHT_MUTE_AUDIO_ARG);
}
