"""GigaAM wav load must not spawn ffmpeg/sox (portable Windows WinError 2)."""

from __future__ import annotations

import array
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import wave
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from jazz_scribe.asr.gigaam_engine import (
    GigaAMEngine,
    _gigaam_wav_loader,
    load_wav_for_gigaam,
    read_wav_pcm16_mono,
)
from jazz_scribe.segmenter import AudioSegment

_AUDIO_TOOL_NAMES = frozenset({"ffmpeg", "ffmpeg.exe", "sox", "sox.exe"})


class _FakeTensor:
    def __init__(self, values: list[float], dtype: object) -> None:
        self.values = list(values)
        self.dtype = dtype

    def clone(self) -> _FakeTensor:
        return _FakeTensor(self.values, self.dtype)

    def to(self, dtype: object = None, **_kwargs: object) -> _FakeTensor:
        return _FakeTensor(self.values, dtype)

    def __truediv__(self, other: float) -> _FakeTensor:
        return _FakeTensor([v / other for v in self.values], "float32")

    def __len__(self) -> int:
        return len(self.values)


class _FakeTorch:
    int16 = "int16"
    float32 = "float32"

    @staticmethod
    def tensor(data: array.array, dtype: object = None) -> _FakeTensor:
        return _FakeTensor([int(x) for x in data], dtype)

    @staticmethod
    def empty(n: int, dtype: object = None) -> _FakeTensor:
        return _FakeTensor([0] * int(n), dtype)


def _write_wav(path: Path, pcm: bytes, rate: int, *, channels: int = 1) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def _install_gigaam_stubs(monkeypatch: pytest.MonkeyPatch) -> dict[str, types.ModuleType]:
    pkg = types.ModuleType("gigaam")
    pkg.__path__ = []  # type: ignore[attr-defined]
    model_mod = types.ModuleType("gigaam.model")
    pre_mod = types.ModuleType("gigaam.preprocess")

    def ffmpeg_load(*_args: object, **_kwargs: object) -> None:
        raise OSError(2, "Не удается найти указанный файл", "ffmpeg")

    model_mod.load_audio = ffmpeg_load  # type: ignore[attr-defined]
    pre_mod.load_audio = ffmpeg_load  # type: ignore[attr-defined]
    pkg.load_audio = ffmpeg_load  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "gigaam", pkg)
    monkeypatch.setitem(sys.modules, "gigaam.model", model_mod)
    monkeypatch.setitem(sys.modules, "gigaam.preprocess", pre_mod)
    return {"pkg": pkg, "model": model_mod, "preprocess": pre_mod}


def test_read_wav_pcm16_mono_roundtrip(tmp_path: Path) -> None:
    pcm = struct.pack("<hh", 16384, -32768)
    path = tmp_path / "chunk.wav"
    _write_wav(path, pcm, 16000)
    got, rate = read_wav_pcm16_mono(str(path))
    assert rate == 16000
    assert got == pcm


def test_read_wav_stereo_downmix(tmp_path: Path) -> None:
    frames = struct.pack("<hh", 1000, 3000) * 4
    path = tmp_path / "stereo.wav"
    _write_wav(path, frames, 16000, channels=2)
    got, rate = read_wav_pcm16_mono(str(path))
    assert rate == 16000
    samples = array.array("h")
    samples.frombytes(got)
    assert list(samples) == [2000, 2000, 2000, 2000]


def test_missing_wav_is_file_not_found(tmp_path: Path) -> None:
    missing = tmp_path / "nope.wav"
    with pytest.raises(FileNotFoundError):
        read_wav_pcm16_mono(str(missing))


def test_non_pcm16_uses_soundfile_without_ffmpeg(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise wave.Error("not pcm16")

    monkeypatch.setattr(wave, "open", boom)

    def _no_subprocess(*_a: object, **_k: object) -> None:
        raise AssertionError("ffmpeg/subprocess must not run")

    monkeypatch.setattr("subprocess.run", _no_subprocess)
    fake = types.ModuleType("soundfile")

    class _Flat:
        def __init__(self, samples: list[int]) -> None:
            self._samples = samples

        def tobytes(self) -> bytes:
            return struct.pack("<" + "h" * len(self._samples), *self._samples)

    class _Frames:
        """soundfile-shaped int16 block. CI unit jobs do not install numpy."""

        ndim = 2
        shape = (1, 2)

        def reshape(self, _n: int) -> _Flat:
            return _Flat([1000, 3000])

    def read(_path: str, dtype: str = "int16", always_2d: bool = True):  # noqa: ARG001
        assert dtype == "int16"
        assert always_2d is True
        return _Frames(), 8000

    fake.read = read  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "soundfile", fake)
    pcm, rate = read_wav_pcm16_mono("float.wav")
    assert rate == 8000
    assert struct.unpack("<h", pcm) == (2000,)


def test_non_pcm16_without_soundfile_is_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise wave.Error("not pcm16")

    monkeypatch.setattr(wave, "open", boom)
    monkeypatch.setitem(sys.modules, "soundfile", None)
    with pytest.raises(OSError, match="soundfile is not installed"):
        read_wav_pcm16_mono("float.wav")


def _forbid_subprocess(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("ffmpeg/subprocess must not run")


def test_load_wav_scales_like_gigaam_and_skips_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    monkeypatch.setattr("subprocess.run", _forbid_subprocess)
    pcm = struct.pack("<hh", 16384, -32768)
    path = tmp_path / "a.wav"
    _write_wav(path, pcm, 16000)
    tensor = load_wav_for_gigaam(str(path))
    assert tensor.values == pytest.approx([0.5, -1.0])
    ints = load_wav_for_gigaam(str(path), return_format="int")
    assert ints.values == [16384, -32768]


def test_load_wav_resamples_to_gigaam_rate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    pcm = struct.pack("<h", 1000) * 8
    path = tmp_path / "low.wav"
    _write_wav(path, pcm, 8000)
    tensor = load_wav_for_gigaam(str(path), sample_rate=16000)
    assert len(tensor.values) == 16


def test_transcribe_swaps_ffmpeg_loader_for_wave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mods = _install_gigaam_stubs(monkeypatch)
    ffmpeg = mods["model"].load_audio
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    seen: dict[str, object] = {}

    def transcribe(path: str) -> str:
        # Same call gigaam.model.GigaAMASR.transcribe makes.
        loader = sys.modules["gigaam.model"].load_audio
        assert loader is load_wav_for_gigaam
        assert sys.modules["gigaam.preprocess"].load_audio is load_wav_for_gigaam
        assert sys.modules["gigaam"].load_audio is load_wav_for_gigaam
        wav = loader(path)
        seen["n"] = len(wav.values)
        seen["first"] = wav.values[0]
        return "  да  "

    fake_model = MagicMock()
    fake_model.transcribe.side_effect = transcribe
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng._model = fake_model
    pcm = struct.pack("<h", 16384) * 160
    text = eng._transcribe_wav_bytes(pcm, 16000)
    assert text == "да"
    assert seen["n"] == 160
    assert seen["first"] == pytest.approx(0.5)
    # Restored so a later real gigaam import is unchanged.
    assert mods["model"].load_audio is ffmpeg
    assert mods["preprocess"].load_audio is ffmpeg
    assert mods["pkg"].load_audio is ffmpeg


def test_loader_restored_when_transcribe_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    mods = _install_gigaam_stubs(monkeypatch)
    ffmpeg = mods["model"].load_audio
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng._model = MagicMock()
    eng._model.transcribe.side_effect = OSError("read fail")
    pcm = struct.pack("<h", 1) * 160
    with pytest.raises(OSError, match="gigaam wav read/transcribe failed"):
        eng._transcribe_wav_bytes(pcm, 16000)
    assert mods["model"].load_audio is ffmpeg


def test_loader_refcount_keeps_patch_until_outer_exits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mods = _install_gigaam_stubs(monkeypatch)
    ffmpeg = mods["model"].load_audio
    with _gigaam_wav_loader():
        assert mods["model"].load_audio is load_wav_for_gigaam
        with _gigaam_wav_loader():
            assert mods["model"].load_audio is load_wav_for_gigaam
        assert mods["model"].load_audio is load_wav_for_gigaam
    assert mods["model"].load_audio is ffmpeg


def _forbid_ffmpeg_and_sox(monkeypatch: pytest.MonkeyPatch) -> None:
    """Portable zip: neither ffmpeg nor sox is on PATH, and neither may be spawned.

    A direct spawn still raises WinError 2 (errno 2), the failure gigaam 0.1.0
    ``load_audio`` produced on Windows when those binaries are absent.
    """
    real_which = shutil.which

    def which(cmd: object, mode: int = os.F_OK, path: str | None = None) -> str | None:
        name = os.path.basename(str(cmd)).lower()
        if name in _AUDIO_TOOL_NAMES:
            return None
        return real_which(str(cmd), mode=mode, path=path)

    def blocked(argv: object = None, *_args: object, **_kwargs: object) -> None:
        blob = argv if argv is not None else _args
        text = " ".join(map(str, blob)) if isinstance(blob, (list, tuple)) else str(blob)
        low = text.lower()
        if "ffmpeg" in low or "sox" in low:
            raise OSError(2, "Не удается найти указанный файл", text)
        raise AssertionError(f"subprocess must not run while reading wav: {text}")

    monkeypatch.setattr(shutil, "which", which)
    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, blocked)


def test_which_ffmpeg_and_sox_are_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    _forbid_ffmpeg_and_sox(monkeypatch)
    assert shutil.which("ffmpeg") is None
    assert shutil.which("sox") is None
    assert shutil.which("ffmpeg.exe") is None
    assert shutil.which("sox.exe") is None


def test_cyrillic_48k_wav_without_ffmpeg_or_sox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Live PCM is 48 kHz. Path may contain Cyrillic and spaces. No ffmpeg/sox."""
    _forbid_ffmpeg_and_sox(monkeypatch)
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    folder = tmp_path / "Документы Jazz"
    folder.mkdir()
    path = folder / "спикер 1.wav"
    pcm = struct.pack("<h", 16000) * 48
    _write_wav(path, pcm, 48000)
    got, rate = read_wav_pcm16_mono(str(path))
    assert rate == 48000
    assert len(got) == len(pcm)
    tensor = load_wav_for_gigaam(str(path), sample_rate=16000)
    # 48 samples @ 48 kHz → 16 samples @ 16 kHz.
    assert len(tensor.values) == 16


def test_transcribe_when_stock_loader_is_winerror2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stock gigaam load_audio raises WinError 2; our swap still returns text."""
    mods = _install_gigaam_stubs(monkeypatch)
    _forbid_ffmpeg_and_sox(monkeypatch)
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    stock = mods["model"].load_audio
    with pytest.raises(OSError) as raised:
        stock("chunk.wav")
    assert raised.value.errno == 2

    folder = tmp_path / "Протоколы"
    folder.mkdir()
    real_mkstemp = tempfile.mkstemp

    def mkstemp(*args: object, **kwargs: object) -> tuple[int, str]:
        kwargs["dir"] = str(folder)
        return real_mkstemp(*args, **kwargs)

    monkeypatch.setattr(tempfile, "mkstemp", mkstemp)
    seen: list[str] = []

    def transcribe(path: str) -> str:
        loader = sys.modules["gigaam.model"].load_audio
        assert loader is load_wav_for_gigaam
        assert sys.modules["gigaam.preprocess"].load_audio is load_wav_for_gigaam
        seen.append(path)
        wav = loader(path)
        assert len(wav.values) == 160
        return "привет"

    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng._model = MagicMock()
    eng._model.transcribe.side_effect = transcribe
    pcm = struct.pack("<h", 16384) * 160
    text = eng._transcribe_wav_bytes(pcm, 16000)
    assert text == "привет"
    assert seen and "Протоколы" in seen[0]
    assert list(folder.glob("*.wav")) == []
    assert mods["model"].load_audio is stock


def test_longform_over_25s_never_spawns_ffmpeg_or_sox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Utterance longer than gigaam's 25 s threshold still uses the wave loader."""
    mods = _install_gigaam_stubs(monkeypatch)
    _forbid_ffmpeg_and_sox(monkeypatch)
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    calls: list[int] = []

    def transcribe(path: str) -> str:
        loader = sys.modules["gigaam.model"].load_audio
        assert loader is load_wav_for_gigaam
        wav = loader(path)
        calls.append(len(wav.values))
        return "фраза"

    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng._model = MagicMock()
    eng._model.transcribe.side_effect = transcribe
    eng._chunk_s = 20.0
    eng._overlap_s = 0.5
    eng._pause_snap_s = 0.0
    n = 420_000  # > 400_000 samples @ 16 kHz (~26 s)
    pcm = struct.pack("<h", 8000) * n
    text = eng.transcribe(
        AudioSegment(
            participant_id="p0",
            seq_start=0,
            seq_end=1,
            sample_rate=16000,
            pcm16_le=pcm,
        )
    )
    assert "фраза" in text
    assert len(calls) >= 2
    assert sum(calls) > 400_000
    assert mods["model"].load_audio is not load_wav_for_gigaam
