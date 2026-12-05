"""RU+EN language router + CPU contention emulation."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.factory import GatedAsrEngine
from jazz_scribe.asr.language_router import LanguageRoutingAsrEngine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.cli import main
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.simulator import run_contention_emulation
from jazz_scribe.vad import EnergyVad


def test_language_router_switches_by_participant() -> None:
    ru = MockAsrEngine(phrases={"*": ["привет"]})
    en = MockAsrEngine(phrases={"*": ["hello"]})
    ru.name = "mock-ru"
    en.name = "mock-en"
    router = LanguageRoutingAsrEngine(
        ru_engine=ru,
        en_engine=en,
        language_by_participant={"p0": "ru", "p1": "en"},
    )
    pcm = b"\x00\x01" * 8000
    t_ru = router.transcribe(
        AudioSegment("p0", 0, 0, 16_000, pcm)
    )
    assert router.last_engine_name == "mock-ru"
    assert router.last_language == "ru"
    assert "привет" in t_ru
    t_en = router.transcribe(
        AudioSegment("p1", 0, 0, 16_000, pcm)
    )
    assert router.last_engine_name == "mock-en"
    assert router.last_language == "en"
    assert "hello" in t_en


def _loud_pcm(seconds: float = 0.5, sample_rate: int = 16_000) -> bytes:
    import math
    import struct

    n = int(sample_rate * seconds)
    return b"".join(
        struct.pack("<h", int(0.25 * 32767 * math.sin(2 * math.pi * 440 * (i / sample_rate))))
        for i in range(n)
    )


def test_build_asr_engine_language_router() -> None:
    # Keep unit test off real GigaAM/Whisper weights: router with mock sides.
    asr = LanguageRoutingAsrEngine(
        ru_engine=MockAsrEngine(phrases={"*": ["раз"]}),
        en_engine=MockAsrEngine(phrases={"*": ["one"]}),
        language_by_participant={"p0": "ru", "p1": "en"},
    )
    eng = GatedAsrEngine(asr, EnergyVad(min_speech_ms=50))
    assert getattr(eng, "set_participant_language", None) is not None
    pcm = _loud_pcm(0.5)
    eng.transcribe(AudioSegment("p0", 0, 0, 16_000, pcm))
    assert eng.last_language == "ru"
    eng.transcribe(AudioSegment("p1", 0, 0, 16_000, pcm))
    assert eng.last_language == "en"


def test_contention_sim_mixed_language_mock(tmp_path: Path) -> None:
    asr = LanguageRoutingAsrEngine(
        ru_engine=MockAsrEngine(phrases={"*": ["привет"]}),
        en_engine=MockAsrEngine(phrases={"*": ["hello"]}),
    )
    metrics = run_contention_emulation(
        meetings_root=tmp_path,
        meeting_id="contend-mixed",
        asr=asr,
        speakers=4,
        rounds=4,
        window_seconds=0.5,
        chunk_seconds=0.25,
        cpu_contention_threads=4,
        mixed_language=True,
        async_asr=True,
        max_queued_audio_seconds=60.0,
    )
    assert metrics["mode"] == "contention-emulator"
    assert metrics["speakers"] == 4
    assert metrics["mixed_language"] is True
    assert metrics["cpu_contention_threads"] == 4
    assert metrics["asr_chunks"] is not None
    meta = json.loads(
        (tmp_path / "contend-mixed" / "run_meta.json").read_text(encoding="utf-8")
    )
    assert meta["source"] == "contention-sim"
    assert isinstance(meta.get("language_map"), dict)


def test_contention_sim_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "contention-sim",
                "--meetings-root",
                str(tmp_path),
                "--meeting-id",
                "cli-contend",
                "--speakers",
                "4",
                "--rounds",
                "3",
                "--cpu-contention-threads",
                "2",
                "--mixed-language",
                "--asr",
                "mock",
            ]
        )
        == 0
    )
    assert (tmp_path / "cli-contend" / "run_meta.json").exists()
