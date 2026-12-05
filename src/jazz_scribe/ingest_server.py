"""TCP newline IPC ingest server (bridge -> pipeline)."""

from __future__ import annotations

import logging
import socketserver
import threading
from collections.abc import Callable

_LOG = logging.getLogger(__name__)

# Peer dropped the socket (Ctrl+C / bridge exit). Expected; do not dump traceback.
_PEER_DISCONNECT = (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)


class _LineHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        on_line: Callable[[bytes], None] = self.server.on_line  # type: ignore[attr-defined]
        try:
            while True:
                try:
                    line = self.rfile.readline()
                except _PEER_DISCONNECT as exc:
                    _LOG.debug(
                        "ingest peer disconnected during read (%s): %s",
                        type(exc).__name__,
                        exc,
                    )
                    break
                if not line:
                    break
                on_line(line)
        except _PEER_DISCONNECT as exc:
            _LOG.debug(
                "ingest peer disconnected (%s): %s",
                type(exc).__name__,
                exc,
            )


class ThreadedTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, host: str, port: int, on_line: Callable[[bytes], None]) -> None:
        self.on_line = on_line
        super().__init__((host, port), _LineHandler)

    def handle_error(self, request, client_address) -> None:  # noqa: ANN001
        """Suppress peer-disconnect noise; keep real errors visible."""
        import sys

        exc = sys.exc_info()[1]
        if isinstance(exc, _PEER_DISCONNECT):
            _LOG.debug(
                "ingest handle_error ignored %s from %s",
                type(exc).__name__,
                client_address,
            )
            return
        super().handle_error(request, client_address)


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
