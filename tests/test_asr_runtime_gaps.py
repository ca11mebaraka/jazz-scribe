"""ASR runtime gaps: memory probe, gigaam mocked, Silero fallback, polish load."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from jazz_scribe.asr.config import PROFILE_MODELS, AsrConfig
from jazz_scribe.asr.gigaam_engine import _CHUNK_SAMPLES, _LONGFORM_SAMPLES, GigaAMEngine
from jazz_scribe.asr.memory import available_ram_mb, recommend_fallback_model
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions, load_term_glossary, polish_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.vad import EnergyVad, SileroVad, build_vad


def test_available_ram_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "4096")
    assert available_ram_mb() == 4096
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "not-int")
    # falls through to platform probe — just must not raise
    available_ram_mb()


def test_available_ram_linux_meminfo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_AVAILABLE_RAM_MB", raising=False)
    mem = tmp_path / "meminfo"
    mem.write_text(
        "MemTotal:       16000000 kB\nMemAvailable:    8000000 kB\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("jazz_scribe.asr.memory.sys.platform", "linux")
    real_open = open

    def fake_open(path, *args, **kwargs):  # noqa: ANN001
        if str(path) == "/proc/meminfo":
            return real_open(mem, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    with patch("builtins.open", fake_open):
        assert available_ram_mb() == 8000000 // 1024


def test_recommend_fallback_none_and_tight() -> None:
    assert recommend_fallback_model("medium", available_ram_mb=None) == "medium"
    assert recommend_fallback_model("unknown-model", available_ram_mb=100) == "small"


def test_mock_set_profile_matches_whisper_profiles() -> None:
    m = MockAsrEngine()
    m.set_profile("balanced")
    assert m.model == PROFILE_MODELS["faster_whisper"]["balanced"] == "medium"
    m.set_profile("quality")
    assert m.model == "large-v3-turbo"
    m.set_profile("fast")
    assert m.model == "small"


def test_gigaam_import_error_message() -> None:
    with patch.dict("sys.modules", {"gigaam": None}):
        # Force ImportError inside __init__
        import builtins

        real_import = builtins.__import__

        def fake_import(name, *a, **k):  # noqa: ANN001
            if name == "gigaam":
                raise ImportError("nope")
            return real_import(name, *a, **k)

        with patch("builtins.__import__", side_effect=fake_import):
            with pytest.raises(ImportError, match="asr-gigaam"):
                GigaAMEngine(AsrConfig(engine="gigaam", profile="fast"))


def test_gigaam_transcribe_chunks_long_audio() -> None:
    from jazz_scribe.asr.gigaam_engine import _DEFAULT_CHUNK_S, _DEFAULT_OVERLAP_S

    fake_model = MagicMock()
    fake_model.transcribe.return_value = {"text": "кусок"}
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_rnnt"
    eng._model = fake_model
    eng._chunk_s = float(_DEFAULT_CHUNK_S)
    eng._overlap_s = float(_DEFAULT_OVERLAP_S)
    # > longform samples
    n = _LONGFORM_SAMPLES + _CHUNK_SAMPLES
    pcm = struct.pack("<h", 1000) * n
    seg = AudioSegment("p", 0, 1, 16000, pcm)
    text = eng.transcribe(seg)
    assert "кусок" in text
    assert fake_model.transcribe.call_count >= 2


def test_gigaam_transcribe_short_string_result() -> None:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = "  привет  "
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = fake_model
    pcm = struct.pack("<h", 500) * 16000  # 1s
    text = eng.transcribe(AudioSegment("p", 0, 1, 16000, pcm))
    assert text == "привет"


def test_gigaam_wav_write_oserror_surfaces() -> None:
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = MagicMock()
    pcm = struct.pack("<h", 500) * 1600
    with patch("wave.open", side_effect=OSError("ENOSPC")):
        with pytest.raises(OSError, match="gigaam wav write failed"):
            eng._transcribe_wav_bytes(pcm, 16000)


def test_gigaam_transcribe_oserror_surfaces() -> None:
    fake_model = MagicMock()
    fake_model.transcribe.side_effect = OSError("read fail")
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = fake_model
    pcm = struct.pack("<h", 500) * 1600
    with pytest.raises(OSError, match="gigaam wav read/transcribe failed"):
        eng._transcribe_wav_bytes(pcm, 16000)


def test_gigaam_unlink_oserror_is_swallowed() -> None:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = "ok"
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = fake_model
    pcm = struct.pack("<h", 500) * 1600
    with patch("os.unlink", side_effect=OSError("busy")):
        assert eng._transcribe_wav_bytes(pcm, 16000) == "ok"


def test_silero_falls_back_to_energy_without_torch() -> None:
    with patch.dict("sys.modules", {"torch": None}):
        vad = SileroVad()
        assert isinstance(vad._energy, EnergyVad)
        silence = b"\x00\x00" * 8000
        assert vad.is_speech(silence, 16000) is False


def test_build_vad_silero_sets_min_speech() -> None:
    vad = build_vad("silero", min_speech_ms=400)
    assert isinstance(vad, SileroVad)
    assert vad._energy.min_speech_ms == 400


def test_load_term_glossary_flat_json_and_toml(tmp_path: Path) -> None:
    j = tmp_path / "g.json"
    j.write_text(json.dumps({"alpha beta": "AlphaBeta"}), encoding="utf-8")
    g = load_term_glossary(j)
    assert g["alpha beta"] == "AlphaBeta"
    t = tmp_path / "g.toml"
    t.write_text('[glossary]\n"x y" = "XY"\n', encoding="utf-8")
    assert load_term_glossary(t)["x y"] == "XY"
    # polish with pack fuzzy path already covered; ensure disabled pack still works
    out = polish_asr_text("alpha beta", options=PolishOptions(term_map=g, numbers=False))
    assert out == "AlphaBeta"
