/**
 * Keep recording / mock session alive when a stray promise rejects.
 * Handlers log and swallow; they must not call process.exit.
 */

let installed = false;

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
    log(`unhandledRejection (recording continues): ${msg.slice(0, 500)}`);
  };
  const onException = (err) => {
    const msg = err && err.stack ? err.stack : String(err);
    log(`uncaughtException (recording continues): ${msg.slice(0, 500)}`);
  };

  process.on("unhandledRejection", onRejection);
  process.on("uncaughtException", onException);

  return () => {
    process.off("unhandledRejection", onRejection);
    process.off("uncaughtException", onException);
    installed = false;
  };
}
