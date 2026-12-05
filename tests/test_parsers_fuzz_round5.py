"""Hypothesis fuzz for TOML configs, glossaries, transcripts, events, CLI args."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.asr.glossary_packs import load_glossary_path, load_pack_file
from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_ERROR, EXIT_OK, EXIT_USAGE
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.selftest.evals_config import load_evals_config
from jazz_scribe.selftest.evals_loop import EvalsState
from jazz_scribe.types import MeetingEvent, TranscriptSegment

_SAFE_TEXT = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc"), blacklist_characters="\x00"),
    max_size=80,
)


@given(st.binary(max_size=400))
@settings(max_examples=40, deadline=None)
def test_evals_toml_fuzz_never_raises(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "evals.toml"
        path.write_bytes(data)
        cfg = load_evals_config(path)
        assert cfg.promote_after_n >= 0
        assert isinstance(cfg.default_asr_profile, str)


@given(_SAFE_TEXT, st.integers(min_value=0, max_value=5), st.floats(allow_nan=False, width=32))
@settings(max_examples=30, deadline=None)
def test_evals_toml_structured_fuzz(desc: str, tier: int, wer: float) -> None:
    # May be invalid TOML (unescaped quotes) — loader must soft-fail.
    body = (
        f"promote_after_n = {tier}\n"
        f'default_asr_profile = "balanced"\n'
        f"[tier.{tier}]\n"
        f"max_wer = {wer}\n"
        f"max_cer = 0.2\n"
        f'description = "{desc}"\n'
    )
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "evals.toml"
        path.write_text(body, encoding="utf-8")
        cfg = load_evals_config(path)
        assert isinstance(cfg.default_asr_profile, str)


@given(st.binary(max_size=500))
@settings(max_examples=40, deadline=None)
def test_glossary_toml_fuzz_never_raises(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "pack.toml"
        path.write_bytes(data)
        pack = load_pack_file(path)
        assert pack.name
        assert isinstance(pack.entries, list)


@given(
    st.dictionaries(
        st.text(min_size=1, max_size=20).filter(lambda s: s.replace("_", "a").isalnum()),
        st.text(min_size=1, max_size=40),
        max_size=8,
    )
)
@settings(max_examples=25, deadline=None)
def test_glossary_flat_json_fuzz(mapping: dict[str, str]) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "g.json"
        path.write_text(json.dumps({"glossary": mapping}, ensure_ascii=False), encoding="utf-8")
        pack = load_glossary_path(path)
        assert isinstance(pack.exact_map(), dict)


@given(st.binary(max_size=300))
@settings(max_examples=30, deadline=None)
def test_transcript_events_jsonl_fuzz(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        store = MeetingStore(Path(td), "fuzz")
        store.transcript_jsonl_path.write_bytes(data)
        store.events_path.write_bytes(data)
        segs = store.read_transcript_segments()
        events = store.read_events()
        assert isinstance(segs, list)
        assert isinstance(events, list)


@given(
    st.lists(
        st.fixed_dictionaries(
            {
                "ts_start": st.just("t0"),
                "ts_end": st.just("t1"),
                "participant_id": st.just("p"),
                "participant_name": _SAFE_TEXT,
                "text": _SAFE_TEXT,
                "engine": st.just("mock"),
                "model": st.just("n/a"),
                "is_partial": st.booleans(),
            }
        ),
        max_size=5,
    )
)
@settings(max_examples=20, deadline=None)
def test_transcript_segment_roundtrip_fuzz(rows: list[dict]) -> None:
    with tempfile.TemporaryDirectory() as td:
        store = MeetingStore(Path(td), "seg-fuzz")
        for row in rows:
            store.append_transcript_segment(
                TranscriptSegment(
                    ts_start=row["ts_start"],
                    ts_end=row["ts_end"],
                    participant_id=row["participant_id"],
                    participant_name=row["participant_name"] or "x",
                    text=row["text"],
                    engine=row["engine"],
                    model=row["model"],
                    is_partial=row["is_partial"],
                )
            )
        loaded = store.read_transcript_segments()
        assert len(loaded) == len(rows)


@given(
    st.sampled_from(
        [
            ["--no-such-flag"],
            ["protocol"],
            ["simulate", "--help"],
            ["evals", "wat"],
            ["meetings", "purge"],
            ["self-check", "--app-home", "/no/such/home-zzz"],
        ]
    )
)
@settings(max_examples=12, deadline=None)
def test_cli_argv_fuzz_exits_cleanly(argv: list[str]) -> None:
    code = main(list(argv))
    assert code in {EXIT_OK, EXIT_USAGE, EXIT_ERROR}


@given(st.binary(max_size=200))
@settings(max_examples=20, deadline=None)
def test_evals_state_fuzz(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "state.json"
        path.write_bytes(data)
        state = EvalsState.load(path)
        assert state.promote_after_n >= 0


def test_meeting_event_append_fuzz_smoke(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "evt")
    store.append_event(MeetingEvent(ts="t", type="note", detail={"x": "юникод"}))
    assert store.read_events()[0]["detail"]["x"] == "юникод"
