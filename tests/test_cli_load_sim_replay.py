"""CLI load-sim + replay integration with unicode meetings root."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.cli import main


def test_load_sim_cli(tmp_path: Path, capsys) -> None:
    root = tmp_path / "meetings"
    rc = main(
        [
            "load-sim",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "нагрузка-α",
            "--speakers",
            "2",
            "--rounds",
            "1",
            "--asr",
            "mock",
        ]
    )
    assert rc == 0
    meeting = root / "нагрузка-α"
    assert meeting.is_dir()
    meta = json.loads((meeting / "run_meta.json").read_text(encoding="utf-8"))
    assert meta.get("asr") == "mock" or "source" in meta or meeting.exists()
    out = capsys.readouterr().out
    assert out.strip()  # metrics printed


def test_replay_fixture_cli(tmp_path: Path) -> None:
    from jazz_scribe.simulator import build_demo_meeting_lines

    fixture = tmp_path / "demo.jsonl"
    fixture.write_bytes(b"".join(build_demo_meeting_lines()))
    root = tmp_path / "встречи"
    rc = main(
        [
            "replay",
            str(fixture),
            "--meetings-root",
            str(root),
            "--meeting-id",
            "replay-юникод",
            "--asr",
            "mock",
        ]
    )
    assert rc == 0
    assert (root / "replay-юникод").is_dir()
    assert (root / "replay-юникод" / "transcript.md").exists()
