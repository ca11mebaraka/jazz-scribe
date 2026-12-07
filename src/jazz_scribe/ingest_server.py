"""TCP newline IPC ingest server (bridge ↔ pipeline, duplex)."""

from __future__ import annotations

import logging
import os
import socket
import socketserver
import threading
from collections.abc import Callable

_LOG = logging.getLogger(__name__)

# Peer dropped the socket (Ctrl+C / bridge exit). Expected; do not dump traceback.
_PEER_DISCONNECT = (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)


def _log_peer_disconnect(where: str, exc: BaseException) -> None:
    """Best-effort DEBUG note; never raise (handlers may be closed on RST/teardown)."""
    try:
        _LOG.debug(
            "ingest peer disconnected %s (%s): %s",
            where,
            type(exc).__name__,
            exc,
        )
    except Exception:
        # logging.handleError would otherwise print a Traceback to stderr.
        pass


class _LineHandler(socketserver.StreamRequestHandler):
    def setup(self) -> None:
        super().setup()
        server: ThreadedTCPServer = self.server  # type: ignore[assignment]
        server.register_client(self.request)

    def finish(self) -> None:
        server: ThreadedTCPServer = self.server  # type: ignore[assignment]
        server.unregister_client(self.request)
        super().finish()

    def handle(self) -> None:
        on_line: Callable[[bytes], None] = self.server.on_line  # type: ignore[attr-defined]
        try:
            while True:
                try:
                    line = self.rfile.readline()
                except _PEER_DISCONNECT as exc:
                    _log_peer_disconnect("during read", exc)
                    break
                if not line:
                    break
                on_line(line)
        except _PEER_DISCONNECT as exc:
            _log_peer_disconnect("", exc)


class ThreadedTCPServer(socketserver.ThreadingTCPServer):
    # POSIX keeps SO_REUSEADDR so a restart can bind during TIME_WAIT.
    # On Windows that flag lets a second live bind the same port, so the
    # operator never sees "address already in use" and the process waits forever.
    allow_reuse_address = os.name != "nt"

    def __init__(self, host: str, port: int, on_line: Callable[[bytes], None]) -> None:
        self.on_line = on_line
        self._clients: list[socket.socket] = []
        self._clients_lock = threading.Lock()
        super().__init__((host, port), _LineHandler)

    def register_client(self, sock: socket.socket) -> None:
        with self._clients_lock:
            if sock not in self._clients:
                self._clients.append(sock)

    def unregister_client(self, sock: socket.socket) -> None:
        with self._clients_lock:
            self._clients = [c for c in self._clients if c is not sock]

    def send_line(self, data: bytes | str) -> int:
        """Write one newline-framed message to all connected bridge clients.

        Returns the number of clients that accepted the write.
        """
        if isinstance(data, str):
            raw = data.encode("utf-8")
        else:
            raw = data
        if not raw.endswith(b"\n"):
            raw = raw + b"\n"
        sent = 0
        with self._clients_lock:
            clients = list(self._clients)
        for sock in clients:
            try:
                sock.sendall(raw)
                sent += 1
            except _PEER_DISCONNECT as exc:
                _LOG.debug(
                    "ingest send_line peer gone (%s): %s",
                    type(exc).__name__,
                    exc,
                )
                self.unregister_client(sock)
            except OSError as exc:
                _LOG.debug("ingest send_line OSError: %s", exc)
                self.unregister_client(sock)
        return sent

    def client_count(self) -> int:
        with self._clients_lock:
            return len(self._clients)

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
