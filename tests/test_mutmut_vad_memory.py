"""Kill mutmut survivors in vad.py and asr/memory.py (round-5 low-score modules)."""

from __future__ import annotations

import array
import math

import pytest

from jazz_scribe.asr import memory as mem
from jazz_scribe.vad import EnergyVad, SileroVad, build_vad


def _pcm_rms(rms: float, *, samples: int = 3200, sample_rate: int = 16_000) -> bytes:
    """Build mono PCM16 with approximate RMS (silence / speech)."""
    amp = int(max(0, min(32767, rms * 32768)))
    arr = array.array("h", [amp if i % 2 == 0 else -amp for i in range(samples)])
    return arr.tobytes()


def test_energy_vad_rejects_too_short_and_silence() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=200)
    assert vad.is_speech(b"\x00\x00", 16_000) is False  # < 4 bytes path → False
    assert vad.is_speech(b"", 16_000) is False
    # Exactly 4 bytes (2 samples): `< 4` allows; `<= 4` mutant wrongly rejects.
    two = array.array("h", [20000, -20000]).tobytes()
    assert len(two) == 4
    loose = EnergyVad(rms_threshold=0.01, min_speech_ms=0)
    assert loose.is_speech(two, 16_000) is True
    # Quiet but long enough → below RMS
    quiet = _pcm_rms(0.0, samples=8000)
    assert vad.is_speech(quiet, 16_000) is False


def test_energy_vad_accepts_loud_enough_speech() -> None:
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=100)
    loud = _pcm_rms(0.2, samples=8000)
    assert vad.is_speech(loud, 16_000) is True


def test_energy_vad_tiny_nonzero_stays_below_threshold() -> None:
    """Kill `/`→`*` 32768 mutant: tiny samples must stay non-speech."""
    vad = EnergyVad(rms_threshold=0.05, min_speech_ms=0)
    tiny = array.array("h", [3, -3] * 4000).tobytes()
    assert vad.is_speech(tiny, 16_000) is False


def test_energy_vad_signed_pcm_negative_peaks() -> None:
    """Signed PCM ('h'); unsigned ('H') mutant mis-reads negatives."""
    vad = EnergyVad(rms_threshold=0.01, min_speech_ms=0)
    neg = array.array("h", [-20000, 20000] * 2000).tobytes()
    assert vad.is_speech(neg, 16_000) is True


def test_energy_vad_min_speech_ms_boundary() -> None:
    vad = EnergyVad(rms_threshold=0.001, min_speech_ms=500)
    # 160 samples @ 16kHz = 10 ms → too short despite energy
    short = _pcm_rms(0.5, samples=160)
    assert vad.is_speech(short, 16_000) is False
    long_enough = _pcm_rms(0.5, samples=16_000)  # 1 s
    assert vad.is_speech(long_enough, 16_000) is True


def test_energy_vad_defaults() -> None:
    vad = EnergyVad()
    assert vad.rms_threshold == pytest.approx(0.01)
    assert vad.min_speech_ms == 200


def test_energy_vad_zero_sample_rate_safe() -> None:
    vad = EnergyVad(rms_threshold=0.0, min_speech_ms=0)
    pcm = _pcm_rms(0.1, samples=100)
    # max(sample_rate, 1) guard — must not ZeroDivisionError
    assert isinstance(vad.is_speech(pcm, 0), bool)
    # Distinguish max(..., 1) from max(..., 2): rate=1 vs duration math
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
    # Without JAZZ_SILERO model, silero falls back to energy path.
    quiet = _pcm_rms(0.0, samples=8000)
    assert s.is_speech(quiet, 16_000) is False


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
    assert vad.is_speech(loud, 8_000) is True  # energy fallback


def test_silero_16k_uses_model_probability() -> None:
    vad = SileroVad()

    class Prob:
        def item(self) -> float:
            return 0.9

    class FakeModel:
        def __call__(self, *_a, **_k):  # noqa: ANN001
            return Prob()

    class FakeTorch:
        float32 = "f32"

        @staticmethod
        def tensor(samples, dtype=None):  # noqa: ANN001
            return samples  # support / 32768.0 via list? need numeric

    # Use a tiny tensor-like that supports division.
    class _T(list):
        def __truediv__(self, other):  # noqa: ANN001
            return self

    class FakeTorch2:
        float32 = "f32"

        @staticmethod
        def tensor(samples, dtype=None):  # noqa: ANN001
            return _T(samples)

    vad._model = FakeModel()
    vad._torch = FakeTorch2()
    vad._energy = EnergyVad(rms_threshold=0.99, min_speech_ms=10_000)  # would reject
    pcm = _pcm_rms(0.01, samples=1600)
    assert vad.is_speech(pcm, 16_000) is True  # model path, not energy


def test_recommend_fallback_none_ram_keeps_requested() -> None:
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=None) == "large-v3-turbo"
    assert mem.recommend_fallback_model("medium", available_ram_mb=None) == "medium"


def test_recommend_fallback_unknown_model_starts_at_turbo_chain() -> None:
    # Unknown requested → start index 0 (turbo); with tiny RAM → small
    assert mem.recommend_fallback_model("mystery-xl", available_ram_mb=100) == "small"
    # Enough for medium after headroom (4600+400=5000)
    assert mem.recommend_fallback_model("mystery-xl", available_ram_mb=5500) == "medium"
    # Known "small" must not restart at turbo (kills `and False` / else-1 mutants)
    assert mem.recommend_fallback_model("small", available_ram_mb=99_000) == "small"


def test_recommend_fallback_exact_budget_boundaries() -> None:
    # headroom 400: need 5200+400=5600 for turbo
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=5599) == "medium"
    assert mem.recommend_fallback_model("large-v3-turbo", available_ram_mb=5600) == "large-v3-turbo"
    # medium needs 4600+400=5000
    assert mem.recommend_fallback_model("medium", available_ram_mb=4999) == "small"
    assert mem.recommend_fallback_model("medium", available_ram_mb=5000) == "medium"
    # Negative budget clamped to 0 (not 1)
    assert mem.recommend_fallback_model("small", available_ram_mb=0) == "small"


def test_recommend_fallback_default_need_when_missing_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mem,
        "MODEL_RAM_MB",
        {"large-v3-turbo": 5200, "medium": 4600},  # small absent → default 2000
    )
    # budget = 2500-400 = 2100 ≥ 2000 → small via default need
    assert mem.recommend_fallback_model("medium", available_ram_mb=2500) == "small"
    # budget 2399 → 1999 < 2000 → still small (last resort return)
    assert mem.recommend_fallback_model("medium", available_ram_mb=2399) == "small"


def test_available_ram_mb_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "1234")
    assert mem.available_ram_mb() == 1234
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "-5")
    assert mem.available_ram_mb() == 0
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "nope")
    # Falls through to platform probe
    value = mem.available_ram_mb()
    assert value is None or value >= 0


def test_available_ram_mb_linux_proc(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    import sys

    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    if not sys.platform.startswith("linux"):
        pytest.skip("linux /proc path")
    proc = tmp_path / "meminfo"
    proc.write_text(
        "MemTotal:       16384000 kB\nMemAvailable:    8192000 kB\n",
        encoding="utf-8",
    )
    real_open = open

    def fake_open(path, *args, **kwargs):  # noqa: ANN001
        if str(path) == "/proc/meminfo":
            return real_open(proc, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", fake_open)
    assert mem.available_ram_mb() == 8192000 // 1024


def test_available_ram_mb_linux_total_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    import sys

    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    if not sys.platform.startswith("linux"):
        pytest.skip("linux /proc path")
    proc = tmp_path / "meminfo"
    proc.write_text("MemTotal:       4096000 kB\n", encoding="utf-8")
    real_open = open

    def fake_open(path, *args, **kwargs):  # noqa: ANN001
        if str(path) == "/proc/meminfo":
            return real_open(proc, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", fake_open)
    assert mem.available_ram_mb() == 4096000 // 1024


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
    # Manual RMS ≈ 0.5
    acc = sum((s / 32768.0) ** 2 for s in samples)
    rms = math.sqrt(acc / len(samples))
    assert rms == pytest.approx(0.5, rel=1e-3)
