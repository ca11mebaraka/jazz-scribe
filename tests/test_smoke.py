"""Smoke tests — keep CI green until real coverage arrives in M2+."""

from jazz_scribe import __version__


def test_package_version() -> None:
    # Shape check only: the literal lives in pyproject/__init__, not here, so a
    # version bump does not need to touch tests.
    assert __version__.count(".") == 2
    assert __version__.split(".")[0] == "0"

def test_truth() -> None:
    assert True
