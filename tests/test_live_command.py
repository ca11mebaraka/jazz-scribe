from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from jazz_scribe.asr import AsrConfig
from jazz_scribe.cli import main
from jazz_scribe.live import check_live_secrets, resolve_live_paths, run_live


def test_check_live_secrets_mock_ok() -> None:
    assert check_live_secrets(mock=True) == []


def test_check_live_secrets_reports_missing(monkeypatch) -> None:
    for key in (
        "JAZZ_SDK_KEY",
        "JAZZ_SDK_KEY_FILE",
        "JAZZ_ROOM_ID",
        "JAZZ_CONFERENCE_ID",
        "JAZZ_ROOM_URL",
        "JAZZ_ROOM_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)
    missing = check_live_secrets(mock=False)
    assert any("JAZZ_SDK_KEY" in m for m in missing)
    assert any("ROOM" in m for m in missing)


def test_resolve_live_paths(tmp_path: Path) -> None:
    paths = resolve_live_paths(tmp_path)
    assert paths.home == tmp_path.resolve()
    assert paths.bridge == tmp_path.resolve() / "bridge"
    assert paths.logs_dir == tmp_path.resolve() / "logs"


def test_live_cli_missing_secrets_exits_2(tmp_path: Path, monkeypatch) -> None:
    for key in (
        "JAZZ_SDK_KEY",
        "JAZZ_ROOM_ID",
        "JAZZ_CONFERENCE_ID",
        "JAZZ_ROOM_URL",
        "JAZZ_ROOM_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)
    code = main(["live", "--app-home", str(tmp_path), "--asr", "mock"])
    assert code == 2


def test_run_live_mock_starts_and_stops(tmp_path: Path, monkeypatch) -> None:
    bridge = tmp_path / "bridge" / "src"
    bridge.mkdir(parents=True)
    (tmp_path / "bridge" / "src" / "index.mjs").write_text(
        "console.log('mock-bridge');\n",
        encoding="utf-8",
    )
    # Skip preflight so FakeProc only covers the bridge child, not version probes.
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    # Fake node: use python -c to exit quickly
    monkeypatch.setattr(
        "jazz_scribe.live.resolve_live_paths",
        lambda app_home=None: SimpleNamespace(
            home=tmp_path,
            bridge=tmp_path / "bridge",
            meetings_root=tmp_path / "meetings",
            logs_dir=tmp_path / "logs",
            env_file=tmp_path / ".env",
            browser_dir=tmp_path / "runtime" / "browser",
            node_exe=Path(sys.executable),
            bundle=tmp_path / "bridge" / "browser" / "join_host.bundle.js",
        ),
    )

    # Override Popen to a short-lived process that does not need real node script.
    class FakeProc:
        def __init__(self, *a, **k):
            self.args = a[0] if a else []
            self._done = False
            self.returncode = 0
            self.stdout = b""
            self.stderr = b""

        def __enter__(self):
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def communicate(self, input=None, timeout=None):  # noqa: A002
            self._done = True
            return self.stdout, self.stderr

        def poll(self):
            if self._done:
                return 0
            self._done = True
            return None

        def terminate(self):
            self._done = True

        def wait(self, timeout=None):
            return 0

        def kill(self):
            self._done = True

    monkeypatch.setattr("jazz_scribe.live.subprocess.Popen", FakeProc)

    wrote = {}

    def write_protocol(store, *, provider):
        wrote["path"] = str(store.protocol_md_path)
        wrote["provider"] = provider

    code = run_live(
        asr_config=AsrConfig(engine="mock", profile="fast"),
        meeting_id="live-test",
        app_home=tmp_path,
        mock=True,
        write_protocol_fn=write_protocol,
    )
    assert code == 0
    assert (tmp_path / "meetings" / "live-test").is_dir()
    assert (tmp_path / "logs" / "bridge-live-test.log").is_file()
    assert (tmp_path / "meetings" / "LATEST").read_text(encoding="utf-8").strip() == "live-test"
    assert wrote["provider"] == "none"
