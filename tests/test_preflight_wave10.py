"""Wave 10: preflight before live — disk/RAM/env/TLS/ASR probe."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig
from jazz_scribe.cli import main
from jazz_scribe.preflight import (
    estimate_wav_hours,
    format_preflight_json,
    format_preflight_text,
    print_live_preflight_warnings,
    probe_salutejazz_host,
    run_asr_self_probe,
    run_preflight,
)


def test_estimate_wav_hours_mono_16k() -> None:
    # 1 hour mono PCM16 @ 16k = 16000*2*3600 bytes
    one_hour = 16_000 * 2 * 3600
    assert estimate_wav_hours(one_hour, tracks=1) == pytest.approx(1.0)
    assert estimate_wav_hours(one_hour * 3, tracks=1) == pytest.approx(3.0)
    assert estimate_wav_hours(one_hour, tracks=2) == pytest.approx(0.5)


def test_preflight_offline_mock_ok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    # Minimal bridge stub so package check can pass when run from tmp.
    bridge = tmp_path / "bridge"
    (bridge / "browser").mkdir(parents=True)
    (bridge / "package.json").write_text("{}", encoding="utf-8")
    (bridge / "browser" / "join_host.bundle.js").write_text("//", encoding="utf-8")
    (bridge / "node_modules").mkdir()
    monkeypatch.setenv("JAZZ_SDK_KEY", "preflight-test-key-not-real")
    monkeypatch.setenv("JAZZ_ROOM_ID", "room-x")
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "secret-pass")
    report = run_preflight(
        app_home=tmp_path,
        asr=AsrConfig(engine="mock", profile="fast"),
        network=False,
        probe_asr=True,
        hours_target=0.01,
    )
    assert report.ok
    ids = {c.id for c in report.checks}
    assert "version" in ids
    assert "disk" in ids
    assert "env_sdk" in ids
    assert "env_password" in ids
    assert "asr_probe" in ids
    assert report.rtf is not None
    text = format_preflight_text(report)
    assert "PASS" in text
    assert "secret-pass" not in text
    assert "preflight-test-key" not in text
    data = json.loads(format_preflight_json(report))
    assert data["ok"] is True
    assert "secret-pass" not in format_preflight_json(report)


def test_asr_probe_rtf_warn_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.segmenter import AudioSegment

    class Slow:
        name = "mock"
        model = "slow"

        def transcribe(self, segment: AudioSegment) -> str:
            import time

            time.sleep(0.05)
            return "x"

    monkeypatch.setattr(
        "jazz_scribe.asr.factory.build_asr_engine",
        lambda cfg: Slow(),
    )
    # 0.05s wall for 0.05s audio → RTF≈1.0 > 0.7
    check, rtf = run_asr_self_probe(
        AsrConfig(engine="mock"), seconds=0.05, rtf_warn=0.7
    )
    assert rtf is not None and rtf > 0.7
    assert check.status == "warn"
    assert "deferred" in check.hint.lower() or "fast" in check.hint.lower()


def test_probe_host_dns_failure() -> None:
    check = probe_salutejazz_host("this-host-should-not-resolve.invalid")
    assert check.status == "fail"
    assert "DNS" in check.message or "dns" in check.id


def test_live_lightweight_warnings_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bridge").mkdir()
    (tmp_path / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    code = print_live_preflight_warnings(
        app_home=tmp_path,
        asr=AsrConfig(engine="mock"),
        mock=True,
    )
    # Mock skips network; missing SDK key is WARN (not FAIL) with --mock.
    out = capsys.readouterr().out
    assert "preflight" in out.lower() or "FAIL" in out or "WARN" in out or "OK" in out
    assert "FAIL [env_sdk]" not in out
    assert code in (None, 2)


def test_cli_preflight_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    bridge = tmp_path / "bridge"
    (bridge / "browser").mkdir(parents=True)
    (bridge / "package.json").write_text("{}", encoding="utf-8")
    (bridge / "browser" / "join_host.bundle.js").write_text("//", encoding="utf-8")
    (bridge / "node_modules").mkdir()
    monkeypatch.setenv("JAZZ_SDK_KEY", "cli-preflight-key-xxxx")
    monkeypatch.setenv("JAZZ_ROOM_URL", "https://salutejazz.ru/calls/x?psw=hidden")
    rc = main(
        [
            "preflight",
            "--app-home",
            str(tmp_path),
            "--asr",
            "mock",
            "--no-network",
            "--json",
        ]
    )
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "checks" in data
    assert "hidden" not in out
    assert "cli-preflight-key" not in out
    assert rc in (0, 1)


_DOTENV_SECRET = "dotenv-sdk-key-should-not-leak"


def _isolate_jazz_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # setenv-then-delenv so monkeypatch restores values load_dotenv may set later.
    for key in (
        "JAZZ_SDK_KEY",
        "JAZZ_SDK_KEY_FILE",
        "JAZZ_ROOM_ID",
        "JAZZ_ROOM_URL",
        "JAZZ_CONFERENCE_ID",
        "JAZZ_ROOM_PASSWORD",
    ):
        monkeypatch.setenv(key, "x")
        monkeypatch.delenv(key)


def _env_sdk(report) -> object:
    return next(c for c in report.checks if c.id == "env_sdk")


def test_cli_preflight_loads_app_home_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    _isolate_jazz_env(monkeypatch)
    (tmp_path / ".env").write_text(f"JAZZ_SDK_KEY={_DOTENV_SECRET}\n", encoding="utf-8")
    main(
        [
            "preflight",
            "--app-home",
            str(tmp_path),
            "--asr",
            "mock",
            "--no-network",
            "--no-asr-probe",
            "--json",
        ]
    )
    out = capsys.readouterr().out
    data = json.loads(out)
    sdk = next(c for c in data["checks"] if c["id"] == "env_sdk")
    assert sdk["status"] == "ok"
    assert _DOTENV_SECRET not in out


def test_cli_preflight_without_dotenv_fails_env_sdk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    _isolate_jazz_env(monkeypatch)
    main(
        [
            "preflight",
            "--app-home",
            str(tmp_path),
            "--asr",
            "mock",
            "--no-network",
            "--no-asr-probe",
            "--json",
        ]
    )
    data = json.loads(capsys.readouterr().out)
    sdk = next(c for c in data["checks"] if c["id"] == "env_sdk")
    assert sdk["status"] == "fail"


def test_run_preflight_mock_missing_sdk_key_is_warn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _isolate_jazz_env(monkeypatch)
    strict = run_preflight(
        app_home=tmp_path,
        asr=AsrConfig(engine="mock"),
        network=False,
        probe_asr=False,
        lightweight=True,
    )
    assert _env_sdk(strict).status == "fail"
    relaxed = run_preflight(
        app_home=tmp_path,
        asr=AsrConfig(engine="mock"),
        network=False,
        probe_asr=False,
        lightweight=True,
        mock=True,
    )
    check = _env_sdk(relaxed)
    assert check.status == "warn"
    assert check.hint == ""


def test_live_preflight_mock_does_not_fail_on_env_sdk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    _isolate_jazz_env(monkeypatch)
    bridge = tmp_path / "bridge"
    (bridge / "browser").mkdir(parents=True)
    (bridge / "package.json").write_text("{}", encoding="utf-8")
    (bridge / "browser" / "join_host.bundle.js").write_text("//", encoding="utf-8")
    (bridge / "node_modules").mkdir()
    import jazz_scribe.preflight as pf

    monkeypatch.setattr(pf, "_check_versions", lambda home: [])
    monkeypatch.setattr(pf, "_check_cpu", lambda: [])
    monkeypatch.setattr(pf, "_check_ram", lambda asr: [])
    code = print_live_preflight_warnings(
        app_home=tmp_path, asr=AsrConfig(engine="mock"), mock=True
    )
    out = capsys.readouterr().out
    assert "[env_sdk]" in out
    assert "FAIL [env_sdk]" not in out
    assert code is None


def test_cli_preflight_help(capsys: pytest.CaptureFixture[str]) -> None:
    # main() swallows SystemExit from argparse --help and returns 0.
    rc = main(["preflight", "--help"])
    assert rc == 0
    out = capsys.readouterr().out + capsys.readouterr().err
    assert "preflight" in out.lower()
    assert "--url" in out
