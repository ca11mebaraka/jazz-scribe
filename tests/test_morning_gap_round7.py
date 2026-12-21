"""Leave, rejoin under a new name, then a new process on the same folder."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_message, encode_pcm_frame


def _event(ts: str, kind: str, name: str) -> bytes:
    return encode_message(
        "event",
        {
            "ts": ts,
            "type": kind,
            "participant_id": "анна",
            "participant_name": name,
        },
    )


def _speech(seq: int) -> bytes:
    return encode_pcm_frame(
        participant_id="анна",
        seq=seq,
        sample_rate=16_000,
        pcm16_le=tone_pcm(16_000, 0.5, amp=0.25),
    )


def _pipe(store: MeetingStore, asr: MockAsrEngine) -> MeetingPipeline:
    return MeetingPipeline(
        store,
        asr,
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
    )


def test_rejoin_renames_next_line_and_restart_keeps_history(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    asr = MockAsrEngine(
        phrases={
            "анна": [
                "до выхода",
                "пока вне комнаты",
                "после возвращения",
                "после рестарта",
            ]
        }
    )
    pipe = _pipe(store, asr)
    pipe.handle_line(_event("2026-12-07T07:30:00Z", "participant_joined", "Анна"))
    pipe.handle_line(_speech(0))
    pipe.handle_line(_event("2026-12-07T07:31:00Z", "participant_left", "Анна"))
    pipe.handle_line(_speech(1))
    pipe.handle_line(_event("2026-12-07T07:32:00Z", "participant_joined", "Анна Петрова"))
    pipe.handle_line(_speech(2))
    pipe.finish()

    rows = store.read_transcript_segments()
    assert [(row.get("participant_name"), row.get("text")) for row in rows] == [
        ("Анна", "до выхода"),
        ("Анна", "пока вне комнаты"),
        ("Анна Петрова", "после возвращения"),
    ]
    saved = store.read_participants_raw()
    assert saved[0]["rejoin_count"] == 1
    assert saved[0]["left_at"] in (None, "")
    assert saved[0]["name"] == "Анна Петрова"

    restarted = _pipe(store, asr)
    assert [row.get("text") for row in store.read_transcript_segments()] == [
        "до выхода",
        "пока вне комнаты",
        "после возвращения",
    ]
    restarted.handle_line(_event("2026-12-07T07:40:00Z", "participant_joined", "Анна Петрова"))
    restarted.handle_line(_speech(3))
    restarted.finish()

    rows = store.read_transcript_segments()
    assert [(row.get("participant_name"), row.get("text")) for row in rows] == [
        ("Анна", "до выхода"),
        ("Анна", "пока вне комнаты"),
        ("Анна Петрова", "после возвращения"),
        ("Анна Петрова", "после рестарта"),
    ]
    saved = store.read_participants_raw()
    # Restart re-announces the same still-present id; that is not a rejoin.
    assert saved[0]["rejoin_count"] == 1
    assert saved[0]["name"] == "Анна Петрова"
