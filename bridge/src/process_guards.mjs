/**
 * Keep recording / mock session alive when a stray promise rejects.
 * Handlers log and swallow; they must not call process.exit.
 * Exception / rejection text is scrubbed so room passwords and tokens
 * never land in logs or crash dumps.
 */

let installed = false;

const SECRET_ENV_KEYS = [
  "JAZZ_SDK_KEY",
  "JAZZ_ROOM_PASSWORD",
  "JAZZ_ROOM_PSW",
  "TYPESAFE_API_KEY",
];

/**
 * Redact known secret values and secret-looking assignments from free text.
 * @param {unknown} value
 * @returns {string}
 */
export function scrubSecretText(value) {
  let text = String(value ?? "");
  for (const key of SECRET_ENV_KEYS) {
    const secret = process.env[key];
    if (secret && secret.length >= 4 && text.includes(secret)) {
      text = text.split(secret).join("***");
    }
  }
  text = text.replace(
    /\b(JAZZ_SDK_KEY|JAZZ_ROOM_PASSWORD|TYPESAFE_API_KEY|password|token|sdkKey|sdk_key)\s*[=:]\s*([^\s,;"']+)/gi,
    "$1=***",
  );
  text = text.replace(/([?&]psw=)([^&\s]+)/gi, "$1***");
  return text;
}

/**
 * Safe argv snapshot for diagnostics (never print raw process.argv in reports).
 * @param {string[]} [argv]
 * @returns {string[]}
 */
export function scrubArgv(argv = process.argv) {
  const out = [];
  let hideNext = false;
  for (const arg of argv) {
    if (hideNext) {
      out.push("***");
      hideNext = false;
      continue;
    }
    const lower = String(arg).toLowerCase();
    if (
      lower === "--password" ||
      lower === "--token" ||
      lower === "--sdk-key" ||
      lower === "--room-password"
    ) {
      out.push(arg);
      hideNext = true;
      continue;
    }
    if (lower.startsWith("--password=") || lower.startsWith("--token=")) {
      out.push(`${arg.split("=")[0]}=***`);
      continue;
    }
    out.push(scrubSecretText(arg));
  }
  return out;
}

/**
 * @param {{ log?: (msg: string) => void }} [opts]
 * @returns {() => void} uninstall
 */
export function installProcessGuards(opts = {}) {
  const log = opts.log || ((msg) => console.error(`[bridge] ${msg}`));
  if (installed) {
    return () => {};
  }
  installed = true;

  const onRejection = (reason) => {
    const msg = reason && reason.stack ? reason.stack : String(reason);
    log(`unhandledRejection (recording continues): ${scrubSecretText(msg).slice(0, 500)}`);
  };
  const onException = (err) => {
    const msg = err && err.stack ? err.stack : String(err);
    log(`uncaughtException (recording continues): ${scrubSecretText(msg).slice(0, 500)}`);
  };

  process.on("unhandledRejection", onRejection);
  process.on("uncaughtException", onException);

  return () => {
    process.off("unhandledRejection", onRejection);
    process.off("uncaughtException", onException);
    installed = false;
  };
}
