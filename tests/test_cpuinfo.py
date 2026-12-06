from __future__ import annotations

import builtins
import subprocess

import pytest

from jazz_scribe import cpuinfo
from jazz_scribe.cpuinfo import physical_cpu_count


def test_physical_cpu_count_positive() -> None:
    n = physical_cpu_count()
    assert isinstance(n, int)
    assert n >= 1


def test_windows_physical_cores_parses_powershell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_check_output(cmd, **_kwargs):  # noqa: ANN001
        if cmd and cmd[0] == "powershell":
            return "8\n"
        raise OSError("no wmic")

    monkeypatch.setattr(subprocess, "check_output", fake_check_output)
    assert cpuinfo._windows_physical_cores() == 8


def test_windows_physical_cores_falls_back_to_wmic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_check_output(cmd, **_kwargs):  # noqa: ANN001
        if cmd and cmd[0] == "powershell":
            raise subprocess.SubprocessError("ps missing")
        if cmd and cmd[0] == "wmic":
            return "NumberOfCores\n4\n4\n"
        raise OSError("boom")

    monkeypatch.setattr(subprocess, "check_output", fake_check_output)
    assert cpuinfo._windows_physical_cores() == 8


def test_physical_cpu_count_win32_uses_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    physical_cpu_count.cache_clear()
    monkeypatch.setattr(cpuinfo.sys, "platform", "win32")
    monkeypatch.setattr(cpuinfo, "_windows_physical_cores", lambda: 6)
    real_open = builtins.open

    def fake_open(path, *args, **kwargs):  # noqa: ANN001
        if str(path) == "/proc/cpuinfo":
            raise OSError("no proc")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)

    def fake_check_output(*_a, **_k):  # noqa: ANN001
        raise OSError("no sysctl")

    monkeypatch.setattr(subprocess, "check_output", fake_check_output)
    try:
        assert physical_cpu_count() == 6
    finally:
        physical_cpu_count.cache_clear()
