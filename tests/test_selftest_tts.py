"""TTS providers for selftest (#74)."""

from __future__ import annotations

import wave
from pathlib import Path

import pytest

from jazz_scribe.selftest.tts import (
    CloudTtsDisabledError,
    FixtureWavProvider,
    SilenceWavProvider,
    build_tts_provider,
    write_silence_wav,
)


def _wav_info(path: Path) -> tuple[int, int, int]:
    with wave.open(str(path), "rb") as wf:
        return wf.getnchannels(), wf.getframerate(), wf.getsampwidth()


def test_write_silence_wav_is_16k_mono(tmp_path: Path) -> None:
    out = tmp_path / "s.wav"
    write_silence_wav(out, duration_ms=250)
    ch, rate, width = _wav_info(out)
    assert ch == 1
    assert rate == 16000
    assert width == 2
    assert out.stat().st_size > 44


def test_silence_provider_synthesize(tmp_path: Path) -> None:
    provider = SilenceWavProvider(out_dir=tmp_path)
    path = provider.synthesize("привет мир", utterance_id="u1")
    assert path.is_file()
    assert path.suffix == ".wav"
    assert _wav_info(path) == (1, 16000, 2)


def test_fixture_provider_uses_existing_or_falls_back(tmp_path: Path) -> None:
    audio_root = tmp_path / "audio" / "smoke_ru"
    audio_root.mkdir(parents=True)
    existing = audio_root / "s1.wav"
    write_silence_wav(existing, duration_ms=100)
    provider = FixtureWavProvider(
        corpus_id="smoke_ru",
        audio_root=tmp_path / "audio",
        fallback=SilenceWavProvider(out_dir=tmp_path / "gen"),
    )
    assert provider.synthesize("ignored", utterance_id="s1") == existing
    generated = provider.synthesize("new text", utterance_id="missing")
    assert generated.is_file()
    assert generated != existing


def test_cloud_tts_disabled_by_default() -> None:
    with pytest.raises(CloudTtsDisabledError):
        build_tts_provider("cloud")


def test_build_tts_provider_fixture_and_silence(tmp_path: Path) -> None:
    silence = build_tts_provider("silence", out_dir=tmp_path)
    assert silence.name == "silence"
    fixture = build_tts_provider(
        "fixture",
        corpus_id="smoke_ru",
        audio_root=tmp_path / "audio",
        out_dir=tmp_path / "gen",
    )
    assert fixture.name == "fixture"


def test_build_unknown_provider_raises() -> None:
    with pytest.raises(ValueError):
        build_tts_provider("not-a-provider")


def test_ensure_wav_16k_mono_python_resamples(tmp_path: Path) -> None:
    from jazz_scribe.selftest.tts import SAMPLE_RATE, ensure_wav_16k_mono

    src = tmp_path / "in.wav"
    # 8 kHz mono tone-ish silence frames
    with wave.open(str(src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x10" * 800)  # 0.1 s
    dst = tmp_path / "out.wav"
    ensure_wav_16k_mono(src, dst)
    ch, rate, width = _wav_info(dst)
    assert (ch, rate, width) == (1, SAMPLE_RATE, 2)
