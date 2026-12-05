"""Shared pytest fixtures: network markers, offline socket ban helpers."""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "network: test needs real TCP sockets (ingest / localhost servers)",
    )
    config.addinivalue_line(
        "markers",
        "gigaam: requires optional gigaam/torch extras",
    )


@pytest.fixture
def ban_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Block outbound/new TCP sockets (offline / no-cloud path).

    Local AF_UNIX and already-open fds are out of scope; create_connection and
    socket() for AF_INET/AF_INET6 raise RuntimeError.
    """

    real_socket = socket.socket

    class _BlockedSocket(real_socket):  # type: ignore[valid-type,misc]
        def __init__(self, *args, **kwargs):  # noqa: ANN002,ANN003
            family = args[0] if args else kwargs.get("family", socket.AF_INET)
            if family in (socket.AF_INET, socket.AF_INET6):
                raise RuntimeError(
                    "network blocked in offline test (unexpected AF_INET socket)"
                )
            super().__init__(*args, **kwargs)

    def _blocked_create_connection(*_a, **_k):  # noqa: ANN002,ANN003
        raise RuntimeError("network blocked in offline test (create_connection)")

    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    monkeypatch.setattr(socket, "create_connection", _blocked_create_connection)
    yield
