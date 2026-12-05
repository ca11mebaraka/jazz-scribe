"""examples/mock-first-meeting must run offline and produce expected artifacts."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_OK

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "mock-first-meeting"
EXPECTED = {
    line.strip()
    for line in (EXAMPLE / "expected-artifacts.txt").read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.strip().startswith("#")
}


@pytest.fixture()
def example_out(tmp_path: Path) -> Path:
    return tmp_path / "out"


def test_example_expected_list_is_nonempty() -> None:
    assert EXPECTED >= {
        "transcript.md",
        "transcript.jsonl",
        "protocol.md",
        "protocol.json",
        "run_meta.json",
        "participants.json",
        "events.jsonl",
    }


def test_example_mock_first_meeting_cli(example_out: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    meetings = example_out / "meetings"
    mid = "mock-first"
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    assert (
        main(
            [
                "simulate",
                "--asr",
                "mock",
                "--meetings-root",
                str(meetings),
                "--meeting-id",
                mid,
                "--protocol",
                "none",
            ]
        )
        == EXIT_OK
    )
    meeting = meetings / mid
    assert main(["protocol", str(meeting), "--provider", "none"]) == EXIT_OK
    missing = sorted(name for name in EXPECTED if not (meeting / name).is_file())
    assert not missing, f"missing artifacts: {missing}"
    proto = (meeting / "protocol.md").read_text(encoding="utf-8")
    assert "Протокол" in proto or "протокол" in proto.casefold()
    assert (meeting / "transcript.md").stat().st_size > 0


def test_example_run_sh_script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if os.name == "nt":
        pytest.skip("run.sh exercised on POSIX; Windows uses run.cmd manually")
    script = EXAMPLE / "run.sh"
    assert script.is_file()
    # Run into a copy-like out by invoking simulate path the script uses under EXAMPLE/out
    # — execute the real script from repo (creates EXAMPLE/out).
    env = os.environ.copy()
    env.pop("JAZZ_SCRIBE_HOME", None)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        ["bash", str(script)],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    meeting = EXAMPLE / "out" / "meetings" / "mock-first"
    missing = sorted(name for name in EXPECTED if not (meeting / name).is_file())
    assert not missing, f"missing: {missing}\n{proc.stdout}"


def test_protocol_accepts_meeting_path(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    sim = ["simulate", "--asr", "mock", "--meetings-root", str(root), "--meeting-id", "p1"]
    assert main(sim) == 0
    assert main(["protocol", str(root / "p1")]) == 0
    assert (root / "p1" / "protocol.md").is_file()
