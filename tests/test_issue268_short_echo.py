"""Synthetic regressions for #268: short 4–9 token cross-speaker echo copies."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import (
    MeetingPipeline,
    _echo_bodies_match,
    _echo_tokens,
    _normalize_echo_body,
)
from jazz_scribe.segmenter import AudioSegment


class _MapAsr:
    name = "mock"
    model = "fixed"
    cpu_threads = 1

    def __init__(self, by_pid: dict[str, str]) -> None:
        self.by_pid = by_pid

    def transcribe(self, segment: AudioSegment) -> str:
        return self.by_pid[segment.participant_id]


def _pcm(seconds: float = 0.4, *, amplitude: int = 4000) -> bytes:
    n = int(16_000 * seconds)
    sample = amplitude.to_bytes(2, "little", signed=True)
    return sample * n


def _pipe(tmp_path: Path, meeting_id: str, asr: _MapAsr) -> MeetingPipeline:
    store = MeetingStore(tmp_path, meeting_id)
    return MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"a": "A Synthetic", "b": "B Synthetic"},
        polish=PolishOptions(enabled=False),
    )


def _rows(pipe: MeetingPipeline) -> list[dict]:
    path = pipe.store.transcript_jsonl_path
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _flush(
    pipe: MeetingPipeline,
    pid: str,
    captured_at: str,
    *,
    seconds: float = 2.0,
    amplitude: int = 4000,
    seq: int = 0,
) -> None:
    pipe._transcribe_and_flush(
        AudioSegment(
            pid,
            seq,
            seq,
            16_000,
            _pcm(seconds, amplitude=amplitude),
            captured_at=captured_at,
        )
    )


def _token_stats(left: str, right: str) -> tuple[int, int, float]:
    left_tokens = _echo_tokens(_normalize_echo_body(left))
    right_tokens = _echo_tokens(_normalize_echo_body(right))
    union = left_tokens | right_tokens
    jaccard = (len(left_tokens & right_tokens) / len(union)) if union else 0.0
    return len(left_tokens), len(right_tokens), jaccard


# Same token set, different order: Jaccard 1.0, 4–9 tokens, ≥15 chars.
_SHORT_ECHO_4 = "перенесём срок релиза завтра"
_SHORT_ECHO_4_COPY = "срок релиза перенесём завтра"
_SHORT_ECHO_6 = "перенесём срок релиза на пятницу утром"
_SHORT_ECHO_6_COPY = "срок релиза перенесём на пятницу утром"
_SHORT_ECHO_9 = "коллеги давайте завтра утром обсудим бюджет маркетинга на квартал"
_SHORT_ECHO_9_COPY = "давайте коллеги завтра утром обсудим бюджет маркетинга на квартал"

# Field-like extra boundary word: Jaccard ~0.78–0.83, still under the short-band 0.90 gate.
_SHORT_J083_A = "давайте завтра обсудим бюджет маркетинга"
_SHORT_J083_B = "давайте завтра обсудим бюджет маркетинга риски"
_SHORT_J078_A = "нужно сегодня согласовать правки договора поставки завтра утром здесь"
_SHORT_J078_B = "нужно сегодня согласовать правки договора поставки завтра"


def test_short_echo_fixtures_are_in_the_four_to_nine_token_band() -> None:
    pairs = [
        (_SHORT_ECHO_4, _SHORT_ECHO_4_COPY, 1.0),
        (_SHORT_ECHO_6, _SHORT_ECHO_6_COPY, 1.0),
        (_SHORT_ECHO_9, _SHORT_ECHO_9_COPY, 1.0),
        (_SHORT_J083_A, _SHORT_J083_B, 0.83),
        (_SHORT_J078_A, _SHORT_J078_B, 0.78),
    ]
    for left, right, expected_j in pairs:
        n_left, n_right, jaccard = _token_stats(left, right)
        assert 4 <= n_left <= 9, (left, n_left)
        assert 4 <= n_right <= 9, (right, n_right)
        assert abs(jaccard - expected_j) < 0.03, (left, right, jaccard)
        assert len(_normalize_echo_body(left)) >= 15
        assert len(_normalize_echo_body(right)) >= 15
        assert _normalize_echo_body(left) != _normalize_echo_body(right)


def test_short_band_matches_only_high_jaccard_copies() -> None:
    """Short 4–9 token copies match only at Jaccard ≥ 0.90; 0.78–0.83 stay."""
    for left, right in (
        (_SHORT_ECHO_4, _SHORT_ECHO_4_COPY),
        (_SHORT_ECHO_6, _SHORT_ECHO_6_COPY),
        (_SHORT_ECHO_9, _SHORT_ECHO_9_COPY),
        (_SHORT_J083_A, _SHORT_J083_B),
        (_SHORT_J078_A, _SHORT_J078_B),
    ):
        n_left, n_right, jaccard = _token_stats(left, right)
        assert n_left < 10 and n_right < 10
        assert 0.77 <= jaccard <= 1.0
        matched = _echo_bodies_match(
            _normalize_echo_body(left), _normalize_echo_body(right)
        )
        if jaccard >= 0.90:
            assert matched, (left, right, jaccard)
        else:
            assert not matched, (left, right, jaccard)


def test_short_high_jaccard_echo_same_second_keeps_one_line(tmp_path: Path) -> None:
    asr = _MapAsr({"a": _SHORT_ECHO_6, "b": _SHORT_ECHO_6_COPY})
    pipe = _pipe(tmp_path, "short-echo-same-second", asr)
    t0 = "2026-12-22T10:00:00Z"
    _flush(pipe, "a", t0, seconds=2.0, amplitude=8000, seq=0)
    _flush(pipe, "b", t0, seconds=2.0, amplitude=500, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "a"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_short_echo_overlap_one_four_nine_seconds(tmp_path: Path) -> None:
    """Acoustic copies with 1–9 s overlap on two tracks keep a single line."""
    cases = [
        ("overlap-1s", "2026-12-22T10:01:00Z", "2026-12-22T10:01:00Z", 1.0, 1.0),
        ("overlap-4s", "2026-12-22T10:02:00Z", "2026-12-22T10:02:05Z", 9.0, 9.0),
        ("overlap-9s", "2026-12-22T10:03:00Z", "2026-12-22T10:03:00Z", 9.0, 9.0),
    ]
    for meeting_id, ts_a, ts_b, dur_a, dur_b in cases:
        asr = _MapAsr({"a": _SHORT_ECHO_9, "b": _SHORT_ECHO_9_COPY})
        pipe = _pipe(tmp_path, meeting_id, asr)
        _flush(pipe, "a", ts_a, seconds=dur_a, amplitude=8000, seq=0)
        _flush(pipe, "b", ts_b, seconds=dur_b, amplitude=400, seq=1)
        rows = _rows(pipe)
        assert len(rows) == 1, (meeting_id, rows)
        assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_short_echo_four_tokens_same_second(tmp_path: Path) -> None:
    asr = _MapAsr({"a": _SHORT_ECHO_4, "b": _SHORT_ECHO_4_COPY})
    pipe = _pipe(tmp_path, "short-echo-4tok", asr)
    t0 = "2026-12-22T10:04:00Z"
    _flush(pipe, "a", t0, seconds=1.5, amplitude=7000, seq=0)
    _flush(pipe, "b", t0, seconds=1.5, amplitude=600, seq=1)
    assert len(_rows(pipe)) == 1
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_chorus_agreements_are_kept(tmp_path: Path) -> None:
    """«да да», «ну да», «это да» on two tracks stay: live chorus, not echo."""
    t0 = "2026-12-22T10:05:00Z"
    for idx, phrase in enumerate(("да да", "ну да", "это да")):
        pipe = _pipe(tmp_path, f"chorus-{idx}", _MapAsr({"a": phrase, "b": phrase}))
        _flush(pipe, "a", t0, seconds=1.0, seq=0)
        _flush(pipe, "b", t0, seconds=1.0, seq=1)
        rows = _rows(pipe)
        assert len(rows) == 2, (phrase, rows)
        assert {row["participant_id"] for row in rows} == {"a", "b"}
        assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_short_live_replies_with_extra_words_are_kept(tmp_path: Path) -> None:
    """Legitimate short replies (Jaccard ~0.78–0.83) must not be dropped."""
    cases = [
        (_SHORT_J083_A, _SHORT_J083_B),
        (_SHORT_J078_A, _SHORT_J078_B),
        (
            "согласен с этим предложением полностью",
            "согласен с этим предложением",
        ),
        (
            "встреча пятнадцатого марта в десять утра",
            "пятнадцатого марта в десять утра",
        ),
        ("давайте перенесём срок релиза на пятницу утром", "давайте перенесём срок"),
    ]
    t0 = "2026-12-22T10:06:00Z"
    for idx, (left, right) in enumerate(cases):
        pipe = _pipe(tmp_path, f"live-short-{idx}", _MapAsr({"a": left, "b": right}))
        _flush(pipe, "a", t0, seconds=3.0, seq=0)
        _flush(pipe, "b", t0, seconds=2.0, seq=1)
        rows = _rows(pipe)
        assert len(rows) == 2, (left, right, rows)
        assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_short_echo_minutes_later_is_kept(tmp_path: Path) -> None:
    asr = _MapAsr({"a": _SHORT_ECHO_6, "b": _SHORT_ECHO_6_COPY})
    pipe = _pipe(tmp_path, "short-echo-minutes", asr)
    _flush(pipe, "a", "2026-12-22T10:00:00Z", seconds=2.0, seq=0)
    _flush(pipe, "b", "2026-12-22T10:03:00Z", seconds=2.0, seq=1)
    assert len(_rows(pipe)) == 2
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_exact_short_phrase_still_uses_existing_gate(tmp_path: Path) -> None:
    phrase = "перенесём срок релиза на пятницу"
    pipe = _pipe(tmp_path, "exact-short", _MapAsr({"a": phrase, "b": phrase}))
    t0 = "2026-12-22T10:07:00Z"
    _flush(pipe, "a", t0, seconds=2.0, amplitude=8000, seq=0)
    _flush(pipe, "b", t0, seconds=2.0, amplitude=500, seq=1)
    assert len(_rows(pipe)) == 1
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1
