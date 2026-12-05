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
    # Missing SDK may fail lightweight when not mock secrets — mock skips network.
    # Without SDK key, env_sdk is fail → returns 2.
    out = capsys.readouterr().out
    assert "preflight" in out.lower() or "FAIL" in out or "WARN" in out or "OK" in out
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


def test_cli_preflight_help(capsys: pytest.CaptureFixture[str]) -> None:
    # main() swallows SystemExit from argparse --help and returns 0.
    rc = main(["preflight", "--help"])
    assert rc == 0
    out = capsys.readouterr().out + capsys.readouterr().err
    assert "preflight" in out.lower()
    assert "--url" in out
