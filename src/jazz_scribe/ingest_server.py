"""TCP newline IPC ingest server (bridge → pipeline)."""

from __future__ import annotations

import socketserver
import threading
from collections.abc import Callable


class _LineHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        on_line: Callable[[bytes], None] = self.server.on_line  # type: ignore[attr-defined]
        while True:
            line = self.rfile.readline()
            if not line:
                break
            on_line(line)


class ThreadedTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, host: str, port: int, on_line: Callable[[bytes], None]) -> None:
        self.on_line = on_line
        super().__init__((host, port), _LineHandler)


def serve_ingest(
    on_line: Callable[[bytes], None],
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> tuple[ThreadedTCPServer, threading.Thread]:
    server = ThreadedTCPServer(host, port, on_line)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread
