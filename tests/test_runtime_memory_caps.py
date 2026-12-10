"""RSS / history caps for long meetings (plateau helpers)."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, mock_open, patch

import pytest

from jazz_scribe.asr import runtime_memory as mem
from jazz_scribe.asr.runtime_memory import (
    CHAT_ID_CAP,
    RTF_SAMPLE_CAP,
    capped_deque,
    env_release_every,
    release_asr_caches,
    rss_mb,
    trim_set,
)


def test_rtf_deque_caps() -> None:
    d = capped_deque(RTF_SAMPLE_CAP)
    for i in range(RTF_SAMPLE_CAP + 200):
        d.append(float(i))
    assert len(d) == RTF_SAMPLE_CAP
    assert d[0] == float(200)


def test_trim_set_caps_chat_ids() -> None:
    values = {f"id-{i}" for i in range(CHAT_ID_CAP + 50)}
    trim_set(values, maxlen=CHAT_ID_CAP)
    assert len(values) == CHAT_ID_CAP
    small = {"a", "b"}
    trim_set(small, maxlen=10)
    assert small == {"a", "b"}


def test_release_asr_caches_noop_safe() -> None:
    release_asr_caches()


def test_rss_mb_reads_linux_vmrss(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mem.sys, "platform", "linux")
    payload = "Name:\tpython\nVmRSS:\t2048 kB\n"
    with patch("builtins.open", mock_open(read_data=payload)):
        assert rss_mb() == pytest.approx(2.0)


def test_rss_mb_linux_falls_back_on_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mem.sys, "platform", "linux")

    def boom(*_a, **_k):  # noqa: ANN001
        raise OSError("gone")

    fake = SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _x: SimpleNamespace(ru_maxrss=4096),
    )
    with patch("builtins.open", side_effect=boom):
        with patch.dict(sys.modules, {"resource": fake}):
            assert rss_mb() == pytest.approx(4.0)


def test_rss_mb_darwin_uses_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mem.sys, "platform", "darwin")
    fake = SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _x: SimpleNamespace(ru_maxrss=2 * 1024 * 1024),
    )
    with patch.dict(sys.modules, {"resource": fake}):
        assert rss_mb() == pytest.approx(2.0)


def test_env_release_every_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "5")
    assert env_release_every() == 5
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "nope")
    assert env_release_every() == 2


def test_rss_mb_windows_uses_working_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Win64 needs typed GetProcessMemoryInfo; stub DLL returns WorkingSet."""
    import ctypes

    monkeypatch.setattr(mem.sys, "platform", "win32")

    class _CFunc:
        """ctypes-like callable that accepts .argtypes/.restype assignment."""

        def __init__(self, fn):  # noqa: ANN001
            self._fn = fn
            self.argtypes = None
            self.restype = None

        def __call__(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return self._fn(*args, **kwargs)

    def _k32_get(_handle, ptr, _cb):  # noqa: ANN001
        # ctypes.byref(obj) exposes the struct as ._obj
        ptr._obj.WorkingSetSize = 5 * 1024 * 1024
        return 1

    fake_kernel = SimpleNamespace(
        GetCurrentProcess=lambda: 42,
        K32GetProcessMemoryInfo=_CFunc(_k32_get),
    )

    def fake_windll(name: str, use_last_error: bool = False):  # noqa: ARG001
        if name == "kernel32":
            return fake_kernel
        raise OSError(f"no {name}")

    boom = SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _x: (_ for _ in ()).throw(OSError("no resource")),
    )
    with patch.object(ctypes, "WinDLL", fake_windll, create=True):
        with patch.dict(sys.modules, {"resource": boom}):
            assert rss_mb() == pytest.approx(5.0)
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "-3")
    assert env_release_every() == 0


def test_rss_mb_windows_pid_sets_closehandle_argtypes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Win64 Toolhelp path must type CloseHandle / OpenProcess (review #213)."""
    import ctypes

    monkeypatch.setattr(mem.sys, "platform", "win32")

    class _CFunc:
        def __init__(self, fn):  # noqa: ANN001
            self._fn = fn
            self.argtypes = None
            self.restype = None

        def __call__(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return self._fn(*args, **kwargs)

    closed: list[object] = []
    opened_access: list[int] = []

    def _open(access, _inherit, _pid):  # noqa: ANN001
        opened_access.append(int(access))
        return 99

    def _close(handle):  # noqa: ANN001
        closed.append(handle)
        return 1

    def _k32_get(_handle, ptr, _cb):  # noqa: ANN001
        ptr._obj.WorkingSetSize = 3 * 1024 * 1024
        return 1

    open_fn = _CFunc(_open)
    close_fn = _CFunc(_close)
    fake_kernel = SimpleNamespace(
        OpenProcess=open_fn,
        CloseHandle=close_fn,
        K32GetProcessMemoryInfo=_CFunc(_k32_get),
    )

    def fake_windll(name: str, use_last_error: bool = False):  # noqa: ARG001
        if name == "kernel32":
            return fake_kernel
        raise OSError(f"no {name}")

    with patch.object(ctypes, "WinDLL", fake_windll, create=True):
        assert mem._rss_mb_windows_pid(1234) == pytest.approx(3.0)
    assert open_fn.argtypes is not None
    assert close_fn.argtypes is not None
    assert closed == [99]
    assert opened_access
    # Must not request PROCESS_VM_READ (0x0010).
    assert all((access & 0x0010) == 0 for access in opened_access)


def test_release_asr_caches_torch_and_trim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mem.sys, "platform", "linux")
    torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: True, empty_cache=MagicMock())
    )
    libc = SimpleNamespace(malloc_trim=MagicMock())
    with patch.dict(sys.modules, {"torch": torch}):
        with patch("ctypes.CDLL", return_value=libc):
            release_asr_caches(trim_heap=True)
    torch.cuda.empty_cache.assert_called_once()
    libc.malloc_trim.assert_called_once_with(0)
