from __future__ import annotations

import logging
import socket
import struct
import time
from pathlib import Path

import pytest

from jazz_scribe.ingest_server import _LineHandler, serve_ingest


class _FakeServer:
    def __init__(self) -> None:
        self.on_line = lambda _line: None


pytestmark = pytest.mark.network

def test_line_handler_treats_connection_reset_as_clean(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _LineHandler.__new__(_LineHandler)
    handler.server = _FakeServer()  # type: ignore[attr-defined]

    class BoomRfile:
        def readline(self) -> bytes:
            raise ConnectionResetError(10054, "An existing connection was forcibly closed")

    handler.rfile = BoomRfile()  # type: ignore[attr-defined]
    with caplog.at_level(logging.DEBUG, logger="jazz_scribe.ingest_server"):
        handler.handle()  # must not raise
    assert any("peer disconnected" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "exc_type",
    [ConnectionResetError, BrokenPipeError, ConnectionAbortedError],
)
def test_line_handler_swallows_peer_disconnect_types(exc_type: type[BaseException]) -> None:
    handler = _LineHandler.__new__(_LineHandler)
    handler.server = _FakeServer()  # type: ignore[attr-defined]

    class BoomRfile:
        def readline(self) -> bytes:
            raise exc_type()

    handler.rfile = BoomRfile()  # type: ignore[attr-defined]
    handler.handle()  # must not raise


def test_tcp_peer_reset_does_not_print_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Simulate bridge hard-close (WinError 10054 style) against a live ingest."""
    lines: list[bytes] = []
    # Windows CI: handler-thread logging can race shutdown and hit a closed
    # stream; logging then prints "--- Logging error ---" + Traceback to stderr
    # (raiseExceptions=True). Suppress that noise so we only assert on real
    # unhandled peer-disconnect dumps from socketserver.handle_error.
    prev_raise = logging.raiseExceptions
    logging.raiseExceptions = False
    server, _t = serve_ingest(lines.append, host="127.0.0.1", port=0)
    host, port = server.server_address
    try:
        sock = socket.create_connection((host, port), timeout=2)
        sock.sendall(b'{"v":1,"kind":"event","payload":{"type":"ping"}}\n')
        # Abrupt RST-like close from client side (linger timeout 0).
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        sock.close()
        time.sleep(0.4)
    finally:
        server.shutdown()
        # Brief settle so handler-thread logging cannot race capsys teardown.
        time.sleep(0.2)
        logging.raiseExceptions = prev_raise

    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "ConnectionResetError" not in err
