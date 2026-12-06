"""Live selftest CLI keeps asr=auto and reports resolved engine."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from jazz_scribe.cli import main
from jazz_scribe.selftest.report import SelftestReport


def test_cli_selftest_live_keeps_auto_and_does_not_force_whisper(tmp_path: Path) -> None:
    report = SelftestReport(
        schema=1,
        started_at="2026-12-05T00:00:00Z",
        ended_at="2026-12-05T00:01:00Z",
        mode="live",
        corpus="smoke_ru",
        asr_profile="balanced",
        asr_engine="gigaam/v2_rnnt",
        tts_provider="fixture",
        metrics={"wer": 0.0, "stage_timings_ms": {"total_wall_ms": 1}},
        pass_=True,
        failed_checks=[],
        app_version="0.1.21",
    )

    with patch("jazz_scribe.selftest.live.run_live_selftest", return_value=(report, 0)) as run:
        code = main(
            [
                "selftest",
                "--mode",
                "live",
                "--out-dir",
                str(tmp_path / "out"),
                "--corpus",
                "smoke_ru",
            ]
        )
    assert code == 0
    kwargs = run.call_args.kwargs
    assert kwargs["asr_engine_name"] == "auto"
    assert kwargs["asr_profile"] == "balanced"


def test_cli_selftest_live_mock_promotes_to_auto(tmp_path: Path) -> None:
    report = MagicMock()
    report.pass_ = True
    report.metrics = {"wer": 0.0, "remote_max_rms": 0.1, "stage_timings_ms": {}}
    report.failed_checks = []
    with patch("jazz_scribe.selftest.live.run_live_selftest", return_value=(report, 0)) as run:
        code = main(
            [
                "selftest",
                "--mode",
                "live",
                "--asr",
                "mock",
                "--out-dir",
                str(tmp_path / "out"),
            ]
        )
    assert code == 0
    assert run.call_args.kwargs["asr_engine_name"] == "auto"


def test_package_windows_script_installs_gigaam_extra() -> None:
    root = Path(__file__).resolve().parents[1]
    text = (root / "scripts" / "package-windows.ps1").read_text(encoding="utf-8")
    assert "asr-gigaam" in text
    assert "download.pytorch.org/whl/cpu" in text
    assert "importlib.import_module" in text
    # Trim must not delete public */testing or */test; only */tests under
    # non-ASR packages. Pre/post-trim import checks cover the Release surface.
    assert "Test-PortableAsrImports" in text
    assert 'Label "pre-trim"' in text
    assert 'Label "post-trim"' in text
    assert "NEVER delete directories named" in text
    assert '@("tests", "test", "testing")' not in text
    assert "faster_whisper" in text and "onnxruntime" in text and "gigaam" in text
    # onnxruntime 1.17.3 (gigaam) vs numpy 2.x — pin after gigaam install.
    assert "numpy>=1.26,<2" in text
    assert "numpy_major=" in text


def test_release_workflow_verifies_gigaam() -> None:
    root = Path(__file__).resolve().parents[1]
    text = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "import faster_whisper, ctranslate2, gigaam" in text
    assert "onnxruntime" in text and "numpy" in text
    assert "maj<2" in text or "maj < 2" in text
    assert "selftest_audio_spike_host.esm.js" in text
    assert "asr-gigaam gigaam=" in text
    assert "live --asr auto" in text
