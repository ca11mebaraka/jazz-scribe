import net from "node:net";

/** Line-framed TCP client to Python ingest_server. */
export function connectTcp(host, port) {
  const socket = net.createConnection({ host, port });
  return new Promise((resolve, reject) => {
    socket.once("connect", () => resolve(socket));
    socket.once("error", reject);
  });
}

/**
 * Connect with exponential backoff (M5 resilience).
 * @param {string} host
 * @param {number} port
 * @param {{ attempts?: number, initialDelayMs?: number, maxDelayMs?: number, onAttempt?: Function }} [opts]
 */
export async function connectTcpWithRetry(host, port, opts = {}) {
  const attempts = opts.attempts ?? 8;
  const initialDelayMs = opts.initialDelayMs ?? 250;
  const maxDelayMs = opts.maxDelayMs ?? 8000;
  let delay = initialDelayMs;
  let lastErr;
  for (let i = 1; i <= attempts; i++) {
    if (opts.onAttempt) opts.onAttempt(i, attempts);
    try {
      const socket = await connectTcp(host, port);
      if (i > 1 && opts.onReconnect) opts.onReconnect(socket, i);
      return socket;
    } catch (err) {
      lastErr = err;
      if (i === attempts) break;
      await new Promise((r) => setTimeout(r, delay));
      delay = Math.min(maxDelayMs, delay * 2);
    }
  }
  const base = lastErr ?? new Error(`connectTcpWithRetry failed after ${attempts} attempts`);
  const hint =
    "Проверьте, что Python ingest слушает порт и антивирус/файрвол не блокирует localhost. " +
    "Перезапустите jazz-scribe live.";
  const wrapped = new Error(
    `Bridge не смог подключиться к ingest после ${attempts} попыток: ${base.message || base}. → ${hint}`,
  );
  wrapped.cause = base;
  throw wrapped;
}

export function writeLine(socket, line) {
  if (!socket.writable) throw new Error("socket not writable");
  socket.write(typeof line === "string" ? line : line);
}

/**
 * Keep a session alive across mid-meeting ingest drops (network flap / WS proxy).
 * Reconnects with the same exponential backoff as connectTcpWithRetry.
 *
 * @param {string} host
 * @param {number} port
 * @param {(socket: import('node:net').Socket, meta: { attempt: number, resumed: boolean }) => Promise<void>} runSession
 * @param {{ attempts?: number, initialDelayMs?: number, maxDelayMs?: number, maxSessionRetries?: number, onAttempt?: Function, onReconnect?: Function, shouldRetry?: (err: unknown) => boolean }} [opts]
 */
export async function runSessionWithReconnect(host, port, runSession, opts = {}) {
  const maxSessionRetries = opts.maxSessionRetries ?? 5;
  const shouldRetry =
    opts.shouldRetry ??
    ((err) => {
      const msg = String(err?.message || err || "").toLowerCase();
      // Clean exit / intentional leave — do not reconnect.
      if (!msg || msg.includes("leave") || msg.includes("shutdown") || msg.includes("ended")) {
        return false;
      }
      return (
        msg.includes("econn") ||
        msg.includes("socket") ||
        msg.includes("closed") ||
        msg.includes("reset") ||
        msg.includes("timed out") ||
        msg.includes("timeout") ||
        msg.includes("ingest")
      );
    });

  let lastErr;
  for (let session = 1; session <= maxSessionRetries; session++) {
    const resumed = session > 1;
    try {
      const socket = await connectTcpWithRetry(host, port, {
        attempts: opts.attempts ?? 8,
        initialDelayMs: opts.initialDelayMs ?? 250,
        maxDelayMs: opts.maxDelayMs ?? 8000,
        onAttempt: opts.onAttempt,
        onReconnect: opts.onReconnect,
      });
      socket.setNoDelay(true);
      if (resumed && opts.onReconnect) {
        try {
          opts.onReconnect(socket, session);
        } catch {
          // best-effort
        }
      }
      await runSession(socket, { attempt: session, resumed });
      return;
    } catch (err) {
      lastErr = err;
      if (session >= maxSessionRetries || !shouldRetry(err)) {
        throw err;
      }
      const delay = Math.min(
        opts.maxDelayMs ?? 8000,
        (opts.initialDelayMs ?? 250) * 2 ** (session - 1),
      );
      await new Promise((r) => setTimeout(r, delay));
    }
  }
  throw lastErr ?? new Error("runSessionWithReconnect failed");
}
