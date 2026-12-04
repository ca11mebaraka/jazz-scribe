import net from "node:net";

/** Line-framed TCP client to Python ingest_server. */
export function connectTcp(host, port) {
  const socket = net.createConnection({ host, port });
  return new Promise((resolve, reject) => {
    socket.once("connect", () => resolve(socket));
    socket.once("error", reject);
  });
}

export function writeLine(socket, line) {
  if (!socket.writable) throw new Error("socket not writable");
  socket.write(typeof line === "string" ? line : line);
}
