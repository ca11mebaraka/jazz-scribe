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
