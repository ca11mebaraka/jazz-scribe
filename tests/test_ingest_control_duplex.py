from __future__ import annotations

import socket
import time

import pytest

from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.transport import encode_control, encode_message

pytestmark = pytest.mark.network

def test_ingest_send_line_reaches_client() -> None:
    received: list[bytes] = []
    server, _t = serve_ingest(received.append, host="127.0.0.1", port=0)
    host, port = server.server_address
    try:
        with socket.create_connection((host, port), timeout=2) as sock:
            sock.settimeout(2)
            # Wait until server registered the client.
            for _ in range(50):
                if server.client_count() >= 1:
                    break
                time.sleep(0.02)
            assert server.client_count() >= 1

            control = encode_control("chat_send", text="hello-duplex")
            n = server.send_line(control)
            assert n == 1

            buf = b""
            deadline = time.time() + 2
            while b"\n" not in buf and time.time() < deadline:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
            assert b"hello-duplex" in buf
            assert b'"type":"control"' in buf or b'"type": "control"' in buf
    finally:
        server.shutdown()


def test_ingest_still_receives_bridge_frames() -> None:
    lines: list[bytes] = []
    server, _t = serve_ingest(lines.append, host="127.0.0.1", port=0)
    host, port = server.server_address
    try:
        with socket.create_connection((host, port), timeout=2) as sock:
            sock.sendall(encode_message("event", {"ts": "t0", "type": "meeting_started"}))
            for _ in range(50):
                if lines:
                    break
                time.sleep(0.02)
        assert lines
        assert b"meeting_started" in lines[0]
    finally:
        server.shutdown()
