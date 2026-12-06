"""Round-10 Hypothesis properties: settings/glossary/sessions/protocol/paths.

Keep example budgets tight; deadline=None — Windows CI I/O jitter is flaky otherwise.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.asr.glossary_packs import GlossaryValidationError, load_pack_file
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import empty_protocol
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.secret_scrub import sanitize_meeting_title
from jazz_scribe.selftest.normalize import normalize_text
from jazz_scribe.session_id import sanitize_meeting_folder_name, sanitize_slug
from jazz_scribe.settings import _read_toml, resolve_str

_SAFE = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc"), blacklist_characters="\x00"),
    min_size=1,
    max_size=40,
).filter(lambda s: bool(s.strip()))

_WIN_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@settings(max_examples=35, deadline=None)
@given(st.binary(max_size=600))
def test_settings_toml_binary_never_raises(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "jazz-scribe.toml"
        path.write_bytes(data)
        loaded = _read_toml(path)
        assert isinstance(loaded, dict)
        got = resolve_str(
            "demo",
            default="fallback",
            env_key="JAZZ_FUZZ_MISSING",
            toml_path=("demo", "value"),
            environ={},
            toml_data=loaded,
        )
        assert got.source in {"toml", "default"}
        assert isinstance(got.value, str)


@settings(max_examples=25, deadline=None)
@given(
    st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters='"\\'),
        max_size=30,
    )
)
def test_settings_structured_toml_soft(value: str) -> None:
    body = f'[logging]\nlevel = "{value}"\n'
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "cfg.toml"
        path.write_text(body, encoding="utf-8")
        data = _read_toml(path)
        assert isinstance(data, dict)


@settings(max_examples=30, deadline=None)
@given(st.binary(max_size=400))
def test_glossary_soft_never_raises(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "pack.toml"
        path.write_bytes(data)
        pack = load_pack_file(path, soft=True)
        assert pack.name
        assert isinstance(pack.entries, list)


@settings(max_examples=20, deadline=None)
@given(st.binary(min_size=0, max_size=120))
def test_glossary_hard_ru_errors(data: bytes) -> None:
    # Always prefix so Hypothesis cannot accidentally emit valid JSON.
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "broken.json"
        path.write_bytes(b"not-json\x00" + data)
        with pytest.raises(GlossaryValidationError) as excinfo:
            load_pack_file(path, soft=False)
        msg = str(excinfo.value).casefold()
        assert any(tok in msg for tok in ("невалид", "не удалось", "глоссар"))


@settings(max_examples=25, deadline=None)
@given(st.binary(max_size=500))
def test_events_jsonl_never_raises(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        store = MeetingStore(Path(td), "fuzz-events")
        store.events_path.write_bytes(data)
        store.meta_path.write_bytes(data)
        events = store.read_events()
        meta = store.read_meta()
        assert isinstance(events, list)
        assert isinstance(meta, dict)


@settings(max_examples=20, deadline=None)
@given(
    st.lists(
        st.fixed_dictionaries(
            {
                "ts": _SAFE,
                "type": st.sampled_from(["note", "marker", "chat", "system"]),
                "detail": st.dictionaries(_SAFE, _SAFE, max_size=3),
            }
        ),
        max_size=6,
    )
)
def test_events_roundtrip(rows: list[dict]) -> None:
    from jazz_scribe.types import MeetingEvent

    with tempfile.TemporaryDirectory() as td:
        store = MeetingStore(Path(td), "evt-rt")
        for row in rows:
            store.append_event(MeetingEvent(ts=row["ts"], type=row["type"], detail=row["detail"]))
        loaded = store.read_events()
        assert len(loaded) == len(rows)
        for src, got in zip(rows, loaded, strict=True):
            assert got.get("type") == src["type"]
            assert got.get("detail") == src["detail"]


@settings(max_examples=30, deadline=None)
@given(st.text(min_size=0, max_size=120))
def test_path_sanitize_invariants(raw: str) -> None:
    slug = sanitize_slug(raw)
    folder = sanitize_meeting_folder_name(raw)
    title = sanitize_meeting_title(raw)
    assert slug and len(slug) <= 40
    assert folder and len(folder) <= 120
    assert isinstance(title, str)
    assert sanitize_slug(slug) == slug
    assert sanitize_meeting_folder_name(folder) == folder
    assert not _WIN_FORBIDDEN.search(folder)
    assert "/" not in slug and "\\" not in slug


@settings(max_examples=25, deadline=None)
@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=100))
def test_polish_and_normalize_idempotent(text: str) -> None:
    once = polish_asr_text(text, options=PolishOptions())
    twice = polish_asr_text(once, options=PolishOptions())
    assert once == twice
    n1 = normalize_text(text)
    n2 = normalize_text(n1)
    assert n1 == n2
    assert isinstance(n1, str)


def _protocol_payload(
    topic: str,
    summary: str,
    participant: str,
    decision: str,
    action: str,
    question: str,
) -> dict:
    return {
        "topic": topic,
        "summary": summary,
        "participants": [{"name": participant}],
        "key_discussions": [{"title": "Тема", "points": ["пункт"]}],
        "decisions": [{"text": decision}],
        "action_items": [{"what": action, "owner": participant}],
        "open_questions": [question],
        "meta": {"mode": "fuzz"},
    }


@settings(max_examples=30, deadline=None)
@given(_SAFE, _SAFE, _SAFE, _SAFE, _SAFE, _SAFE)
def test_protocol_roundtrip(
    topic: str,
    summary: str,
    participant: str,
    decision: str,
    action: str,
    question: str,
) -> None:
    data = _protocol_payload(topic, summary, participant, decision, action, question)
    proto = parse_protocol(data)
    again = parse_protocol(proto.to_dict())
    assert again.topic == topic.strip()
    assert again.summary == summary.strip()
    assert again.to_dict()["topic"] == proto.to_dict()["topic"]
    assert again.to_dict()["summary"] == proto.to_dict()["summary"]


@settings(max_examples=25, deadline=None)
@given(st.one_of(st.none(), st.booleans(), st.integers(), st.lists(st.integers(), max_size=3)))
def test_protocol_invalid_is_ru_validation(bad: object) -> None:
    with pytest.raises(ProtocolValidationError) as excinfo:
        parse_protocol(bad)  # type: ignore[arg-type]
    assert "протокол" in str(excinfo.value).casefold() or "объект" in str(excinfo.value).casefold()


def test_empty_protocol_roundtrips() -> None:
    proto = empty_protocol(mode="offline", warnings=["тест"])
    again = parse_protocol(proto.to_dict())
    assert again.topic == "Без темы"
    assert again.summary.strip()
    assert again.meta.get("mode") == "offline"
