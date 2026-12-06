"""Near-MAX_PATH and spaced/Cyrillic roots (Windows portable zip risk)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.self_check import run_self_check
from jazz_scribe.types import MeetingEvent


def test_meeting_store_under_near_max_path(tmp_path: Path) -> None:
    """Stay under Linux limits but approach Windows MAX_PATH (~260) depth."""
    root = tmp_path
    for part in (
        "Users",
        "Иван Петров",
        "Documents",
        "Jazz Scribe",
        "встречи архив 2026",
    ):
        root = root / part
    pad = "п" * max(8, 200 - len(str(root)))
    root = root / f"каталог {pad}"
    root.mkdir(parents=True, exist_ok=True)
    store = MeetingStore(root, "сессия Q1 roadmap")
    store.write_meta({"note": "длинный путь", "path_len": len(str(store.path))})
    store.append_event(
        MeetingEvent(ts="t0", type="meeting_started", detail={"room": "Зал А"})
    )
    assert store.read_meta()["note"] == "длинный путь"
    assert store.read_events()[0]["detail"]["room"] == "Зал А"
    assert "Иван" in str(store.path) or " " in str(store.path)


def test_self_check_long_path_probe_from_deep_home(tmp_path: Path) -> None:
    home = tmp_path / ("deep-" + "я" * 80) / "jazz-scribe-home"
    home.mkdir(parents=True)
    result = run_self_check(app_home=home)
    # Probe must not crash; deep home may warn about MAX_PATH proximity.
    assert isinstance(result.ok, bool)
    blob = " ".join(result.checks + result.warnings + result.failures)
    assert "long path" in blob.casefold() or "длинн" in blob.casefold() or "путь" in blob
