"""RSS / history caps for long meetings (plateau helpers)."""

from __future__ import annotations

from jazz_scribe.asr.runtime_memory import (
    CHAT_ID_CAP,
    RTF_SAMPLE_CAP,
    capped_deque,
    release_asr_caches,
    trim_set,
)


def test_rtf_deque_caps() -> None:
    d = capped_deque(RTF_SAMPLE_CAP)
    for i in range(RTF_SAMPLE_CAP + 200):
        d.append(float(i))
    assert len(d) == RTF_SAMPLE_CAP
    assert d[0] == float(200)


def test_trim_set_caps_chat_ids() -> None:
    values = {f"id-{i}" for i in range(CHAT_ID_CAP + 50)}
    trim_set(values, maxlen=CHAT_ID_CAP)
    assert len(values) == CHAT_ID_CAP


def test_release_asr_caches_noop_safe() -> None:
    release_asr_caches()
