"""External corpora (SOVA RuDevices) selection + cache helpers."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import pytest

from jazz_scribe.selftest.corpus import load_corpora_up_to_tier, load_corpus
from jazz_scribe.selftest.evals_config import load_evals_config
from jazz_scribe.selftest.external_corpora import (
    SOVA_CORE_N,
    SOVA_CORPUS_ID,
    SOVA_DEFAULT_N,
    SOVA_DEFAULT_SEED,
    SOVA_TAGS,
    SOVA_TIER,
    build_fixture_from_manifest,
    build_manifest_payload,
    external_audio_path_for,
    light_normalize_ref,
    resolve_sova_alias,
    text_has_numbers,
    verify_cache_against_manifest,
)

REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "evals" / "corpora" / SOVA_CORPUS_ID / "manifest.json"
PACKAGED = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "jazz_scribe"
    / "selftest"
    / "fixtures"
    / f"{SOVA_CORPUS_ID}.json"
)


def test_resolve_sova_aliases() -> None:
    assert resolve_sova_alias("sova").corpus_id == SOVA_CORPUS_ID
    assert resolve_sova_alias("sova_rudevices").corpus_id == SOVA_CORPUS_ID
    with pytest.raises(KeyError):
        resolve_sova_alias("nope")


def test_light_normalize_ref() -> None:
    assert light_normalize_ref("  привет\tмир  ") == "привет мир"


def test_committed_manifest_and_fixture() -> None:
    assert MANIFEST.is_file()
    assert PACKAGED.is_file()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["corpus_id"] == SOVA_CORPUS_ID
    assert manifest["license"] == "CC-BY-4.0"
    assert manifest["seed"] == SOVA_DEFAULT_SEED
    assert manifest["n"] == SOVA_DEFAULT_N
    assert manifest.get("core_n", SOVA_CORE_N) == SOVA_CORE_N
    assert manifest["tier"] == SOVA_TIER
    assert len(manifest["entries"]) == SOVA_DEFAULT_N
    core = [e for e in manifest["entries"] if "core" in (e.get("tags") or [])]
    expansion = [e for e in manifest["entries"] if "expansion" in (e.get("tags") or [])]
    assert len(core) == SOVA_CORE_N
    assert len(expansion) == SOVA_DEFAULT_N - SOVA_CORE_N
    strata_seen = set()
    for entry in manifest["entries"]:
        assert entry["id"].startswith("sova_test_")
        assert len(entry["sha256_wav"]) == 64
        assert entry["text"] == light_normalize_ref(entry["text"])
        n_words = len(entry["text"].split())
        tags = set(entry.get("tags") or [])
        strata_seen |= tags
        if "long" in tags:
            assert 2 <= n_words <= 40
            assert float(entry["duration_s"]) <= 10.0
        else:
            assert 2 <= n_words <= 18
            assert float(entry["duration_s"]) <= 6.0
    # Stratified expansion must cover hard buckets (speaker ids unavailable on RuDevices).
    assert {"numbers", "fast", "noisy", "long", "expansion"} <= strata_seen
    fixture = json.loads(PACKAGED.read_text(encoding="utf-8"))
    assert fixture["id"] == SOVA_CORPUS_ID
    assert fixture["tier"] == SOVA_TIER
    assert fixture["golden"] is False
    assert set(fixture["tags"]) >= set(SOVA_TAGS)
    assert len(fixture["utterances"]) == SOVA_DEFAULT_N
    # No audio blobs in the committed fixture.
    raw = PACKAGED.read_text(encoding="utf-8")
    assert "RIFF" not in raw


def test_text_has_numbers() -> None:
    assert text_has_numbers("встреча в сорок два")
    assert text_has_numbers("версия 0.1.9")
    assert not text_has_numbers("просто разговор")


def test_tier5_in_evals_config() -> None:
    cfg = load_evals_config()
    t5 = cfg.tier(5)
    assert t5.max_wer == 0.55
    assert t5.max_cer == 0.35


def test_sova_not_in_synthetic_tiers() -> None:
    packaged_dir = PACKAGED.parent
    up_to_2 = {c.id for c in load_corpora_up_to_tier(2, fixtures_dir=packaged_dir)}
    assert SOVA_CORPUS_ID not in up_to_2
    up_to_5 = {c.id for c in load_corpora_up_to_tier(5, fixtures_dir=packaged_dir)}
    assert SOVA_CORPUS_ID in up_to_5


def test_load_sova_fixture_points_at_cache_path() -> None:
    corpus = load_corpus(SOVA_CORPUS_ID, fixtures_dir=PACKAGED.parent)
    assert corpus.tier == SOVA_TIER
    assert "external" in corpus.tags
    expected = external_audio_path_for(SOVA_CORPUS_ID, corpus.utterances[0].id)
    assert expected is not None
    assert corpus.utterances[0].audio_wav == expected


def test_build_manifest_roundtrip_without_wav_bytes() -> None:
    entries = [
        {
            "id": "sova_test_00001",
            "split": "test",
            "row_index": 1,
            "text": "проверка речи",
            "duration_s": 1.5,
            "sha256_wav": "a" * 64,
            "tags": list(SOVA_TAGS),
        }
    ]
    manifest = build_manifest_payload(entries, seed=1)
    fixture = build_fixture_from_manifest(manifest)
    assert fixture["utterances"][0]["text"] == "проверка речи"
    assert fixture["max_wer"] == 0.55


def test_verify_cache_detects_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    manifest = {
        "entries": [
            {
                "id": "sova_test_99999",
                "sha256_wav": "b" * 64,
            }
        ]
    }
    ok, bad = verify_cache_against_manifest(manifest, app_home=tmp_path)
    assert ok == []
    assert bad == ["sova_test_99999"]


def test_verify_cache_hit_when_wav_present(tmp_path: Path) -> None:
    audio_dir = tmp_path / "corpora" / SOVA_CORPUS_ID / "audio"
    audio_dir.mkdir(parents=True)
    uid = "sova_test_00000"
    wav_path = audio_dir / f"{uid}.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    digest = __import__("hashlib").sha256(wav_path.read_bytes()).hexdigest()
    manifest = {"entries": [{"id": uid, "sha256_wav": digest}]}
    ok, bad = verify_cache_against_manifest(manifest, app_home=tmp_path)
    assert ok == [uid]
    assert bad == []
