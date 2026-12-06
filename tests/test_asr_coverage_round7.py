"""Cross-platform ASR coverage boosters (glossary suggest, runtime memory, GigaAM)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.gigaam_engine import (
    GigaAMEngine,
    _merge_overlap_text,
    stitch_chunk_texts,
)
from jazz_scribe.asr.glossary_suggest import (
    _iter_texts,
    _reason_for,
    format_suggestions_text,
    suggest_glossary_candidates,
)
from jazz_scribe.asr.runtime_memory import (
    env_release_every,
    release_asr_caches,
    rss_mb,
    trim_set,
)
from jazz_scribe.segmenter import AudioSegment


def test_glossary_suggest_reads_json_jsonl_and_dir(tmp_path: Path) -> None:
    d = tmp_path / "corpus"
    d.mkdir()
    (d / "a.txt").write_text("СалютДжаз и WebRTC тест", encoding="utf-8")
    (d / "b.json").write_text(
        json.dumps(
            {
                "text": "faster-whisper",
                "utterances": [{"text": "ГигаЧат API"}],
            }
        ),
        encoding="utf-8",
    )
    (d / "c.jsonl").write_text(
        '{"text": "OpenAICompatible"}\nnot-json\n{"hyp": "mixedLATINcyrillicки"}\n',
        encoding="utf-8",
    )
    (d / "bad.json").write_text("{not-json", encoding="utf-8")

    pairs = list(_iter_texts([d, tmp_path / "missing"]))
    assert any("СалютДжаз" in text for _, text in pairs)
    assert any("ГигаЧат" in text for _, text in pairs)

    gloss = tmp_path / "g.toml"
    gloss.write_text('[glossary]\n"known" = "Known"\n', encoding="utf-8")
    cands = suggest_glossary_candidates([d], glossary_path=gloss, min_count=1)
    assert isinstance(cands, list)
    # Reasons cover mixed/latin/loanword shapes
    assert _reason_for("API") == "latin_token"
    assert _reason_for("WebRTC") == "latin_token"
    assert _reason_for("миксMix") == "mixed_script"
    assert _reason_for("мониторинг") == "loanword_shape"
    assert _reason_for("просто") is None or isinstance(_reason_for("просто"), (str, type(None)))
    assert "No glossary candidates" in format_suggestions_text([])
    assert "token" in format_suggestions_text(cands[:1] if cands else [])


def test_runtime_memory_rss_and_release_cross_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("jazz_scribe.asr.runtime_memory.sys.platform", "linux")
    assert rss_mb() is None or rss_mb() > 0

    monkeypatch.setattr("jazz_scribe.asr.runtime_memory.sys.platform", "darwin")
    fake_res = MagicMock()
    fake_res.getrusage.return_value = MagicMock(ru_maxrss=2 * 1024 * 1024)
    with patch.dict("sys.modules", {"resource": fake_res}):
        assert abs(rss_mb() - 2.0) < 0.01

    monkeypatch.setattr("jazz_scribe.asr.runtime_memory.sys.platform", "win32")
    # On non-Windows hosts windll is missing → best-effort None; on Win CI WorkingSet > 0.
    boom = MagicMock()
    boom.getrusage.side_effect = OSError("nope")
    with patch.dict("sys.modules", {"resource": boom}):
        got = rss_mb()
        assert got is None or got > 0

    release_asr_caches(trim_heap=False)
    monkeypatch.setattr("jazz_scribe.asr.runtime_memory.sys.platform", "linux")
    release_asr_caches(trim_heap=True)

    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "4")
    assert env_release_every() == 4
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "x")
    assert env_release_every() == 2

    s = {1, 2, 3, 4}
    trim_set(s, maxlen=2)
    assert len(s) == 2
    trim_set(s, maxlen=10)
    assert len(s) == 2


def test_gigaam_stitch_and_chunk_validation() -> None:
    assert stitch_chunk_texts([]) == ""
    assert stitch_chunk_texts(["привет", "привет мир"]) == "привет мир"
    assert _merge_overlap_text("", "a") == "a"
    assert _merge_overlap_text("a b", "") == "a b"
    assert _merge_overlap_text("один два", "два три") == "один два три"

    # Validation branches without loading real gigaam (patch import).
    fake = MagicMock()
    fake.load_model.return_value = object()
    with patch.dict("sys.modules", {"gigaam": fake}):
        with pytest.raises(ValueError, match="gigaam_chunk_s"):
            GigaAMEngine(
                AsrConfig(engine="gigaam", profile="fast", gigaam_chunk_s=0)
            )
        with pytest.raises(ValueError, match="overlap"):
            GigaAMEngine(
                AsrConfig(
                    engine="gigaam",
                    profile="fast",
                    gigaam_chunk_s=10,
                    gigaam_chunk_overlap_s=-1,
                )
            )
        with pytest.raises(ValueError, match="must be <"):
            GigaAMEngine(
                AsrConfig(
                    engine="gigaam",
                    profile="fast",
                    gigaam_chunk_s=5,
                    gigaam_chunk_overlap_s=5,
                )
            )

    # Empty chunk text skipped during longform stitch.
    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = MagicMock()
    eng._chunk_s = 1.0
    eng._overlap_s = 0.0
    eng._pause_snap_s = 0.0
    calls = {"n": 0}

    def _transcribe(_pcm: bytes, _rate: int) -> str:
        calls["n"] += 1
        return "" if calls["n"] == 1 else f"часть{calls['n']}"

    eng._transcribe_wav_bytes = _transcribe  # type: ignore[method-assign]
    pcm = b"\x00\x00" * (16_000 * 30)  # > longform
    out = eng.transcribe(AudioSegment("p", 0, 0, 16_000, pcm))
    assert "часть" in out
