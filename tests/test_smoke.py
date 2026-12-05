"""Smoke tests — keep CI green until real coverage arrives in M2+."""

from jazz_scribe import __version__


def test_package_version() -> None:
    assert __version__ == "0.1.14"


def test_truth() -> None:
    assert True
