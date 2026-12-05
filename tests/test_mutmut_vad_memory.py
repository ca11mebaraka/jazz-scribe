"""Kill mutmut survivors in vad.py and asr/memory.py (round 5–6)."""

from __future__ import annotations

import array
import math
import sys
from pathlib import Path

import pytest

from jazz_scribe.asr import memory as mem
from jazz_scribe.vad import (
    EnergyVad,
    SileroVad,
    build_vad,
    load_silero_model,
    silero_env_enabled,
)


def _pcm_rms(rms: float, *, samples: int = 3200, sample_rate: int = 16_000) -> bytes:
    """Build mono PCM16 with approximate RMS (silence / speech)."""
    amp = int(max(0, min(32767, rms * 32768)))
    arr = array.array("h", [amp if i % 2 == 0 else -amp for i in range(samples)])
    return arr.tobytes()


def test_energy_vad_rejects_too_short_and_silence() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=200)
    assert vad.is_speech(b"\x00\x00", 16_000) is False
    assert vad.is_speech(b"", 16_000) is False
    two = array.array("h", [20000, -20000]).tobytes()
    assert len(two) == 4
    loose = EnergyVad(rms_threshold=0.01, min_speech_ms=0)
    assert loose.is_speech(two, 16_000) is True
    quiet = _pcm_rms(0.0, samples=8000)
    assert vad.is_speech(quiet, 16_000) is False


def test_energy_vad_accepts_loud_enough_speech() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=100)
    loud = _pcm_rms(0.2, samples=8000)
    assert vad.is_speech(loud, 16_000) is True


def test_energy_vad_tiny_nonzero_stays_below_threshold() -> None:
    vad = EnergyVad(rms_threshold=0.05, min_speech_ms=0)
    tiny = array.array("h", [3, -3] * 4000).tobytes()
    assert vad.is_speech(tiny, 16_000) is False


def test_energy_vad_signed_pcm_negative_peaks() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=0)
    neg = array.array("h", [-20000, 20000] * 2000).tobytes()
    assert vad.is_speech(neg, 16_000) is True


def test_energy_vad_min_speech_ms_boundary() -> None:
    vad = EnergyVad(rms_threshold=0.001, min_speech_ms=500)
    short = _pcm_rms(0.5, samples=160)
    assert vad.is_speech(short, 16_000) is False
    long_enough = _pcm_rms(0.5, samples=16_000)
    assert vad.is_speech(long_enough, 16_000) is True


def test_energy_vad_defaults() -> None:
    vad = EnergyVad()
    # Product default: slightly stricter RMS cuts Whisper silence hallucinations.
    assert vad.rms_threshold == pytest.approx(0.01)
    assert vad.min_speech_ms == 200


def test_energy_vad_zero_sample_rate_safe() -> None:
    vad = EnergyVad(rms_threshold=0.0, min_speech_ms=0)
    pcm = _pcm_rms(0.1, samples=100)
    assert isinstance(vad.is_speech(pcm, 0), bool)
    assert vad.is_speech(pcm, 1) is True


def test_build_vad_energy_and_silero_fallback() -> None:
    defaulted = build_vad()
    assert isinstance(defaulted, EnergyVad)
    assert defaulted.min_speech_ms == 200
    e = build_vad("energy", min_speech_ms=150)
    assert isinstance(e, EnergyVad)
    assert e.min_speech_ms == 150
    s = build_vad("silero", min_speech_ms=180)
    assert isinstance(s, SileroVad)
    assert s._energy.min_speech_ms == 180
    quiet = _pcm_rms(0.0, samples=8000)
    assert s.is_speech(quiet, 16_000) is False


def test_silero_env_enabled_variants() -> None:
    assert silero_env_enabled({"JAZZ_SILERO": "1"}) is True
    assert silero_env_enabled({"JAZZ_SILERO": "TRUE"}) is True
    assert silero_env_enabled({"JAZZ_SILERO": "yes"}) is True
    assert silero_env_enabled({"JAZZ_SILERO": "0"}) is False
    assert silero_env_enabled({}) is False
    assert silero_env_enabled({"JAZZ_SILERO": ""}) is False


def test_load_silero_model_success_and_failure() -> None:
    class Hub:
        @staticmethod
        def load(**kwargs):  # noqa: ANN003
            assert kwargs["repo_or_dir"] == "snakers4/silero-vad"
            assert kwargs["model"] == "silero_vad"
            assert kwargs["trust_repo"] is True
            return ("MODEL", "utils")

    class Torch:
        hub = Hub()

    assert load_silero_model(Torch()) == "MODEL"

    class BadHub:
        @staticmethod
        def load(**_k):  # noqa: ANN003
            raise RuntimeError("offline")

    class BadTorch:
        hub = BadHub()

    assert load_silero_model(BadTorch()) is None


def test_silero_init_loads_when_env_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SILERO", "1")

    class Hub:
        @staticmethod
        def load(**_k):  # noqa: ANN003
            return ("LOADED", None)

    class Torch:
        hub = Hub()
        float32 = "f32"

    monkeypatch.setitem(sys.modules, "torch", Torch())
    vad = SileroVad()
    assert vad._model == "LOADED"
    assert vad._torch is not None


def test_silero_init_skips_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_SILERO", raising=False)

    class Hub:
        @staticmethod
        def load(**_k):  # noqa: ANN003
            raise AssertionError("must not load")

    class Torch:
        hub = Hub()

    monkeypatch.setitem(sys.modules, "torch", Torch())
    vad = SileroVad()
    assert vad._model is None


def test_silero_non_16k_falls_back_to_energy() -> None:
    vad = SileroVad()

    class FakeModel:
        def __call__(self, *_a, **_k):  # noqa: ANN001
            raise AssertionError("should not call silero for non-16k")

    class FakeTorch:
        float32 = "f32"

        @staticmethod
        def tensor(*_a, **_k):  # noqa: ANN001
            raise AssertionError("tensor unused for non-16k")

    vad._model = FakeModel()
    vad._torch = FakeTorch()
    vad._energy = EnergyVad(rms_threshold=0.01, min_speech_ms=50)
    loud = _pcm_rms(0.3, samples=4000)
    assert vad.is_speech(loud, 8_000) is True


def test_silero_16k_probability_threshold() -> None:
    vad = SileroVad()

    class _T(list):
        def __truediv__(self, other):  # noqa: ANN001
            return self

    class FakeTorch:
        float32 = "f32"

        @staticmethod
        def tensor(samples, dtype=None):  # noqa: ANN001
            return _T(samples)

    class Prob:
        def __init__(self, v: float) -> None:
            self.v = v

        def item(self) -> float:
            return self.v

    class FakeModel:
        def __init__(self, v: float) -> None:
            self.v = v

        def __call__(self, *_a, **_k):  # noqa: ANN001
            return Prob(self.v)

    vad._torch = FakeTorch()
    vad._energy = EnergyVad(rms_threshold=0.99, min_speech_ms=10_000)
    pcm = _pcm_rms(0.01, samples=1600)
    vad._model = FakeModel(0.5)
    assert vad.is_speech(pcm, 16_000) is True
    vad._model = FakeModel(0.49)
    assert vad.is_speech(pcm, 16_000) is False


def test_silero_model_exception_falls_back() -> None:
    vad = SileroVad()

    class Boom:
        float32 = "f32"

        @staticmethod
        def tensor(*_a, **_k):  # noqa: ANN001
            raise RuntimeError("cuda oops")

    vad._model = object()
    vad._torch = Boom()
    vad._energy = EnergyVad(rms_threshold=0.01, min_speech_ms=50)
    loud = _pcm_rms(0.3, samples=4000)
    assert vad.is_speech(loud, 16_000) is True


def test_recommend_fallback_none_ram_keeps_requested() -> None:
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=None) == "large-v3-turbo"
    assert mem.recommend_fallback_model("medium", available_ram_mb=None) == "medium"


def test_recommend_fallback_unknown_model_starts_at_turbo_chain() -> None:
    assert mem.recommend_fallback_model("mystery-xl", available_ram_mb=100) == "small"
    assert mem.recommend_fallback_model("mystery-xl", available_ram_mb=5500) == "medium"
    assert mem.recommend_fallback_model("small", available_ram_mb=99_000) == "small"


def test_recommend_fallback_exact_budget_boundaries() -> None:
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=5599) == "medium"
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=5600) == "large-v3-turbo"
    assert mem.recommend_fallback_model("medium", available_ram_mb=4999) == "small"
    assert mem.recommend_fallback_model("medium", available_ram_mb=5000) == "medium"
    assert mem.recommend_fallback_model("small", available_ram_mb=0) == "small"
    assert mem._HEADROOM_MB == 400


def test_recommend_fallback_default_need_when_missing_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mem,
        "MODEL_RAM_MB",
        {"large-v3-turbo": 5200, "medium": 4600},
    )
    assert mem.recommend_fallback_model("medium", available_ram_mb=2500) == "small"
    assert mem.recommend_fallback_model("medium", available_ram_mb=2399) == "small"


def test_parse_ram_override() -> None:
    assert mem._parse_ram_override(None) is None
    assert mem._parse_ram_override("") is None
    assert mem._parse_ram_override("1234") == 1234
    assert mem._parse_ram_override("-5") == 0
    assert mem._parse_ram_override("nope") is None


def test_available_ram_mb_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "1234")
    assert mem.available_ram_mb() == 1234
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "-5")
    assert mem.available_ram_mb() == 0
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "nope")
    value = mem.available_ram_mb()
    assert value is None or value >= 0


def test_ram_from_linux_meminfo_file(tmp_path: Path) -> None:
    proc = tmp_path / "meminfo"
    proc.write_text(
        "MemTotal:       16384000 kB\nMemAvailable:    8192000 kB\n",
        encoding="utf-8",
    )
    assert mem._ram_from_linux_meminfo(str(proc)) == 8192000 // 1024
    proc.write_text("MemTotal:       4096000 kB\n", encoding="utf-8")
    assert mem._ram_from_linux_meminfo(str(proc)) == 4096000 // 1024
    proc.write_text("SomethingElse: 1\n", encoding="utf-8")
    assert mem._ram_from_linux_meminfo(str(proc)) is None
    assert mem._ram_from_linux_meminfo(str(tmp_path / "missing")) is None


def test_available_ram_mb_linux_uses_helper(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    monkeypatch.setattr(mem.sys, "platform", "linux")
    proc = tmp_path / "meminfo"
    proc.write_text("MemAvailable:    2048000 kB\n", encoding="utf-8")
    monkeypatch.setattr(mem, "_ram_from_linux_meminfo", lambda path="/proc/meminfo": 2000)
    assert mem.available_ram_mb() == 2000


def test_available_ram_mb_win32_uses_helper(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    monkeypatch.setattr(mem.sys, "platform", "win32")
    monkeypatch.setattr(mem, "_ram_from_win32", lambda: 4096)
    assert mem.available_ram_mb() == 4096


def test_available_ram_mb_other_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    monkeypatch.setattr(mem.sys, "platform", "darwin")
    assert mem.available_ram_mb() is None


def test_ram_from_win32_handles_ctypes_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    fake = types.ModuleType("ctypes")

    class Boom:
        def __getattr__(self, name: str):  # noqa: ANN001
            raise OSError("no kernel32")

    fake.Structure = type("Structure", (), {})
    fake.c_ulong = int
    fake.c_ulonglong = int
    fake.sizeof = lambda *_a, **_k: 64
    fake.byref = lambda x: x
    fake.windll = Boom()
    monkeypatch.setitem(sys.modules, "ctypes", fake)
    assert mem._ram_from_win32() is None


def test_ram_from_win32_success_reads_avail_phys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Kill Win32 field/division mutants by asserting exact MiB from ullAvailPhys."""
    import ctypes as real_ctypes
    import types

    fake = types.ModuleType("ctypes")
    fake.Structure = real_ctypes.Structure
    fake.c_ulong = real_ctypes.c_ulong
    fake.c_ulonglong = real_ctypes.c_ulonglong
    fake.sizeof = real_ctypes.sizeof
    fake.byref = real_ctypes.byref

    avail_bytes = 3 * 1024 * 1024 * 1024  # 3 GiB

    def global_memory_status_ex(stat_ref) -> int:  # noqa: ANN001
        # byref wraps; underlying object has ullAvailPhys
        obj = getattr(stat_ref, "_obj", stat_ref)
        obj.ullAvailPhys = avail_bytes
        obj.ullTotalPhys = avail_bytes * 2
        return 1

    class Kernel32:
        GlobalMemoryStatusEx = staticmethod(global_memory_status_ex)

    class Windll:
        kernel32 = Kernel32()

    fake.windll = Windll()
    monkeypatch.setitem(sys.modules, "ctypes", fake)
    assert mem._ram_from_win32() == 3 * 1024  # MiB


def test_build_vad_default_equals_explicit_energy() -> None:
    import inspect

    a = build_vad()
    b = build_vad("energy")
    assert type(a) is type(b) is EnergyVad
    assert a.min_speech_ms == b.min_speech_ms == 200
    # Default name must be the literal used by callers/docs.
    assert inspect.signature(build_vad).parameters["name"].default == "energy"


def test_silero_env_uses_empty_default_for_missing_key() -> None:
    class OnlyGet:
        def get(self, key: str, default: object = "SENTINEL") -> object:
            assert key == "JAZZ_SILERO"
            # Real code must pass default "" so missing → not enabled.
            assert default == ""
            return default

    assert silero_env_enabled(OnlyGet()) is False  # type: ignore[arg-type]


def test_model_ram_table_and_chain_consistency() -> None:
    assert mem.MODEL_RAM_MB["small"] < mem.MODEL_RAM_MB["medium"]
    assert mem.MODEL_RAM_MB["medium"] < mem.MODEL_RAM_MB["large-v3-turbo"]
    assert mem._FALLBACK_CHAIN[0] == "large-v3-turbo"
    assert mem._FALLBACK_CHAIN[-1] == "small"


def test_energy_rms_math_matches_manual() -> None:
    samples = array.array("h", [16384, -16384] * 100)
    pcm = samples.tobytes()
    vad = EnergyVad(rms_threshold=0.0, min_speech_ms=0)
    assert vad.is_speech(pcm, 16_000) is True
    acc = sum((s / 32768.0) ** 2 for s in samples)
    rms = math.sqrt(acc / len(samples))
    assert rms == pytest.approx(0.5, rel=1e-3)
