"""Synthetic regressions for #264: fuzzy cross-speaker echo copies."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, _echo_bodies_match, _normalize_echo_body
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
        names={
            "a": "A Synthetic",
            "b": "B Synthetic",
            "sess-1": "P1 Synthetic",
            "sess-2": "P1 Synthetic",
        },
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
    amplitude: int = 4000,
    seq: int = 0,
) -> None:
    pipe._transcribe_and_flush(
        AudioSegment(pid, seq, seq, 16_000, _pcm(amplitude=amplitude), captured_at=captured_at)
    )


def test_echo_bodies_match_fuzzy_boundaries_and_extra_word() -> None:
    left = _normalize_echo_body("давайте перенесём срок релиза на пятницу утром")
    right = _normalize_echo_body("давайте перенесём срок релиза на пятницу утром пожалуйста")
    assert left != right
    assert _echo_bodies_match(left, right)
    different = _normalize_echo_body("совершенно другая длинная реплика второго спикера")
    assert not _echo_bodies_match(left, different)


def test_fuzzy_echo_same_second_keeps_one_line(tmp_path: Path) -> None:
    """(a) Same phrase, extra word / different boundary, two tracks, same second."""
    asr = _MapAsr(
        {
            "a": "давайте перенесём срок релиза на пятницу утром",
            "b": "давайте перенесём срок релиза на пятницу утром пожалуйста",
        }
    )
    pipe = _pipe(tmp_path, "echo-fuzzy", asr)
    t0 = "2026-12-21T10:00:00Z"
    _flush(pipe, "a", t0, amplitude=8000, seq=0)
    _flush(pipe, "b", t0, amplitude=500, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "a"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_short_affirmations_are_not_echo_suppressed(tmp_path: Path) -> None:
    """(b) «да» / «нет» / «угу» pass even if both speakers say them together."""
    asr = _MapAsr({"a": "да", "b": "да"})
    pipe = _pipe(tmp_path, "echo-short-da", asr)
    t0 = "2026-12-21T10:01:00Z"
    _flush(pipe, "a", t0, seq=0)
    _flush(pipe, "b", t0, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert {r["participant_id"] for r in rows} == {"a", "b"}
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0

    asr2 = _MapAsr({"a": "нет", "b": "угу"})
    pipe2 = _pipe(tmp_path, "echo-short-net", asr2)
    _flush(pipe2, "a", t0, seq=0)
    _flush(pipe2, "b", t0, seq=1)
    assert len(_rows(pipe2)) == 2
    assert pipe2.metrics_snapshot()["echo_suppressed_count"] == 0


def test_same_phrase_minutes_later_is_kept(tmp_path: Path) -> None:
    """(c) Repeating a similar phrase minutes later is a real utterance."""
    asr = _MapAsr(
        {
            "a": "давайте перенесём срок релиза на пятницу утром",
            "b": "давайте перенесём срок релиза на пятницу утром пожалуйста",
        }
    )
    pipe = _pipe(tmp_path, "echo-minutes", asr)
    _flush(pipe, "a", "2026-12-21T10:00:00Z", seq=0)
    _flush(pipe, "b", "2026-12-21T10:03:00Z", seq=1)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_fuzzy_echo_after_overlap_merge_uses_canonical_id(tmp_path: Path) -> None:
    """(d) After #263 overlap-merge, echo vs another speaker uses canonical id."""
    asr = _MapAsr(
        {
            "b": "давайте перенесём срок релиза на пятницу утром",
            "sess-2": "давайте перенесём срок релиза на пятницу утром пожалуйста",
            "sess-1": "отдельная длинная реплика того же человека после склейки",
        }
    )
    pipe = _pipe(tmp_path, "echo-merge", asr)
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T11:00:00Z",
            "type": "participant_joined",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T11:00:01Z",
            "type": "participant_joined",
            "participant_id": "b",
            "participant_name": "B Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T11:13:38Z",
            "type": "participant_joined",
            "participant_id": "sess-2",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T11:13:50Z",
            "type": "participant_left",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    t0 = "2026-12-21T11:14:00Z"
    _flush(pipe, "b", t0, amplitude=8000, seq=0)
    _flush(pipe, "sess-2", t0, amplitude=400, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 1
    assert rows[0]["participant_id"] == "b"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1

    # Surviving alias of the merged person is the same speaker as sess-1,
    # so a distinct phrase is kept and is not treated as cross-speaker echo.
    _flush(pipe, "sess-1", "2026-12-21T11:14:02Z", amplitude=7000, seq=2)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert rows[1]["participant_id"] == "sess-1"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 1


def test_same_person_aliases_are_not_cross_speaker_echo(tmp_path: Path) -> None:
    """Copies on two session ids of one merged person must not self-suppress."""
    asr = _MapAsr(
        {
            "sess-1": "давайте перенесём срок релиза на пятницу утром",
            "sess-2": "давайте перенесём срок релиза на пятницу утром пожалуйста",
        }
    )
    pipe = _pipe(tmp_path, "echo-alias-self", asr)
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T12:00:00Z",
            "type": "participant_joined",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T12:13:38Z",
            "type": "participant_joined",
            "participant_id": "sess-2",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T12:13:50Z",
            "type": "participant_left",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    t0 = "2026-12-21T12:14:00Z"
    _flush(pipe, "sess-1", t0, seq=0)
    _flush(pipe, "sess-2", t0, seq=1)
    rows = _rows(pipe)
    # Same canonical speaker: cross-speaker echo gate does not apply.
    assert len(rows) == 2
    assert {r["participant_id"] for r in rows} == {"sess-1"}
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_deferred_fuzzy_echo_hours_apart_not_suppressed(tmp_path: Path) -> None:
    """Deferred catch-up: fuzzy copies hours apart by captured_at must both stay."""
    asr = _MapAsr(
        {
            "a": "давайте перенесём срок релиза на пятницу утром",
            "b": "давайте перенесём срок релиза на пятницу утром пожалуйста",
        }
    )
    pipe = _pipe(tmp_path, "echo-deferred-fuzzy", asr)
    _flush(pipe, "a", "2026-12-21T08:00:00Z", seq=0)
    _flush(pipe, "b", "2026-12-21T11:00:00Z", seq=1)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert rows[0]["ts_start"] == "2026-12-21T08:00:00Z"
    assert rows[1]["ts_start"] == "2026-12-21T11:00:00Z"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_overlapping_but_different_live_speech_kept(tmp_path: Path) -> None:
    """Two live speakers in the same second with different phrases stay."""
    asr = _MapAsr(
        {
            "a": "я думаю что этот срок релиза слишком жёсткий",
            "b": "предлагаю обсудить бюджет маркетинга на квартал",
        }
    )
    pipe = _pipe(tmp_path, "echo-live-diff", asr)
    t0 = "2026-12-21T10:05:00Z"
    _flush(pipe, "a", t0, seq=0)
    _flush(pipe, "b", t0, seq=1)
    assert len(_rows(pipe)) == 2
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_contained_short_confirmation_is_not_echo(tmp_path: Path) -> None:
    """(B1-a) Long replica A + short confirmation B (≥15 chars) whose words sit in A."""
    long_a = "давайте перенесём срок релиза на пятницу утром и согласуем бюджет"
    short_b = "давайте перенесём срок"
    assert len(_normalize_echo_body(short_b)) >= 15
    asr = _MapAsr({"a": long_a, "b": short_b})
    pipe = _pipe(tmp_path, "echo-contained-confirm", asr)
    t0 = "2026-12-21T10:06:00Z"
    _flush(pipe, "a", t0, seq=0)
    _flush(pipe, "b", t0, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert {r["participant_id"] for r in rows} == {"a", "b"}
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0
    left = _normalize_echo_body(long_a)
    right = _normalize_echo_body(short_b)
    assert not _echo_bodies_match(left, right)


def test_contained_date_or_amount_is_not_echo(tmp_path: Path) -> None:
    """(B1-b) Date or amount inside a longer replica is live speech, not echo."""
    long_date = "встречаемся пятнадцатого марта в десять утра в переговорной"
    short_date = "пятнадцатого марта в десять"
    long_amount = "бюджет проекта составляет сто двадцать тысяч рублей на квартал"
    short_amount = "сто двадцать тысяч рублей"
    assert len(_normalize_echo_body(short_date)) >= 15
    assert len(_normalize_echo_body(short_amount)) >= 15

    pipe_date = _pipe(tmp_path, "echo-contained-date", _MapAsr({"a": long_date, "b": short_date}))
    t0 = "2026-12-21T10:07:00Z"
    _flush(pipe_date, "a", t0, seq=0)
    _flush(pipe_date, "b", t0, seq=1)
    assert len(_rows(pipe_date)) == 2
    assert pipe_date.metrics_snapshot()["echo_suppressed_count"] == 0
    assert not _echo_bodies_match(_normalize_echo_body(long_date), _normalize_echo_body(short_date))

    pipe_amt = _pipe(
        tmp_path, "echo-contained-amount", _MapAsr({"a": long_amount, "b": short_amount})
    )
    _flush(pipe_amt, "a", t0, seq=0)
    _flush(pipe_amt, "b", t0, seq=1)
    assert len(_rows(pipe_amt)) == 2
    assert pipe_amt.metrics_snapshot()["echo_suppressed_count"] == 0
    assert not _echo_bodies_match(
        _normalize_echo_body(long_amount), _normalize_echo_body(short_amount)
    )


def test_contained_short_phrase_first_then_long_is_kept(tmp_path: Path) -> None:
    """(B1-c) Symmetric order: short live replica first, long replica second."""
    short_b = "давайте перенесём срок"
    long_a = "давайте перенесём срок релиза на пятницу утром и согласуем бюджет"
    asr = _MapAsr({"a": long_a, "b": short_b})
    pipe = _pipe(tmp_path, "echo-contained-reverse", asr)
    t0 = "2026-12-21T10:08:00Z"
    _flush(pipe, "b", t0, seq=0)
    _flush(pipe, "a", t0, seq=1)
    rows = _rows(pipe)
    assert len(rows) == 2
    assert rows[0]["participant_id"] == "b"
    assert rows[1]["participant_id"] == "a"
    assert pipe.metrics_snapshot()["echo_suppressed_count"] == 0


def test_near_equal_boundary_shift_still_matches_as_echo() -> None:
    """Field copies were nearly equal in length, with 1–3 boundary words."""
    left = _normalize_echo_body("давайте завтра обсудим бюджет маркетинга на квартал и риски")
    right = _normalize_echo_body("завтра обсудим бюджет маркетинга на квартал и риски проекта")
    assert left != right
    assert _echo_bodies_match(left, right)
