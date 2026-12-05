"""Shared ASR engine pool for concurrent meetings on one machine/process."""

from __future__ import annotations

import threading
from typing import Any

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.factory import build_asr_engine

_lock = threading.RLock()
_engines: dict[str, AsrEngine] = {}
_refs: dict[str, int] = {}


def _key(config: AsrConfig) -> str:
    return "|".join(
        [
            str(config.engine).lower(),
            str(config.profile),
            str(config.model or ""),
            str(config.device),
            str(config.compute_type),
            str(config.vad),
            str(config.language),
            str(bool(config.low_memory)),
        ]
    )


def acquire_shared_asr(config: AsrConfig | None = None) -> AsrEngine:
    """Return a process-wide shared engine for the config fingerprint.

    Concurrent meetings reuse weights in memory (GigaAM/Whisper are huge);
    each MeetingPipeline still has isolated store/dirs/ports.
    """
    cfg = config or AsrConfig()
    # Record-only / mock stay unshared so tests can assert isolation of counters.
    eng = str(cfg.engine).lower()
    if eng in {"mock", "none", "record", "record_only"}:
        return build_asr_engine(cfg)
    k = _key(cfg)
    with _lock:
        if k not in _engines:
            _engines[k] = build_asr_engine(cfg)
            _refs[k] = 0
        _refs[k] += 1
        return _engines[k]


def release_shared_asr(engine: AsrEngine, config: AsrConfig | None = None) -> None:
    """Drop a refcount; unload when the last concurrent meeting finishes."""
    cfg = config or AsrConfig()
    eng = str(cfg.engine).lower()
    if eng in {"mock", "none", "record", "record_only"}:
        return
    k = _key(cfg)
    with _lock:
        if k not in _refs:
            return
        _refs[k] = max(0, _refs[k] - 1)
        if _refs[k] == 0:
            _engines.pop(k, None)
            _refs.pop(k, None)
            release = getattr(engine, "close", None)
            if callable(release):
                try:
                    release()
                except Exception:  # noqa: BLE001
                    pass


def reset_shared_asr_pool_for_tests() -> None:
    """Test helper: clear pool state between cases."""
    with _lock:
        _engines.clear()
        _refs.clear()


def pool_stats() -> dict[str, Any]:
    with _lock:
        return {
            "engines": len(_engines),
            "refs": dict(_refs),
            "keys": sorted(_engines.keys()),
        }
