"""Cross-process exclusive lock (Windows msvcrt / POSIX fcntl)."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def _lock_nb(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def exclusive_file_lock(
    lock_path: Path,
    *,
    timeout_s: float = 60.0,
    poll_s: float = 0.05,
) -> Iterator[None]:
    """Hold an advisory exclusive lock on ``lock_path`` until the context exits.

    Used so two OS processes writing the same meeting folder do not interleave
    JSONL / atomic replace (threading.Lock alone is per-process).
    """
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
    locked = False
    try:
        deadline = time.monotonic() + max(0.0, timeout_s)
        while True:
            try:
                _lock_nb(fd)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"file lock timeout: {lock_path}") from None
                time.sleep(poll_s)
        yield
    finally:
        if locked:
            try:
                _unlock(fd)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass
