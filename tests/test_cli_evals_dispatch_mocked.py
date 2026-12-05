"""CLI evals/selftest-dual-join dispatch with mocked backends (not evals logic)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from jazz_scribe.cli import main


def test_evals_status_loads_state(tmp_path: Path, capsys) -> None:
    ed = tmp_path / "evals"
    ed.mkdir()
    fake = SimpleNamespace(
        target_tier=1,
        streak_pass=2,
        promote_after_n=3,
        asr_profile="balanced",
        last_run_id="run-x",
    )
    with patch("jazz_scribe.selftest.evals_loop.EvalsState.load", return_value=fake):
        with patch("jazz_scribe.selftest.evals_loop.default_evals_dir", return_value=ed):
            rc = main(["evals", "status", "--evals-dir", str(ed)])
    assert rc == 0
    assert "target_tier=1" in capsys.readouterr().out


def test_evals_fetch_corpus_mocked(tmp_path: Path, capsys) -> None:
    spec = SimpleNamespace(corpus_id="sova_rudevices")
    result = SimpleNamespace(
        corpus_id="sova_rudevices",
        status="ok",
        n_audio=3,
        cache_dir=tmp_path / "cache",
        note="cached",
        manifest_path=tmp_path / "m.json",
        fixture_path=tmp_path / "f.json",
    )
    with (
        patch(
            "jazz_scribe.selftest.external_corpora.resolve_sova_alias",
            return_value=spec,
        ),
        patch(
            "jazz_scribe.selftest.external_corpora.fetch_sova_corpus",
            return_value=result,
        ),
    ):
        rc = main(["evals", "fetch-corpus", "sova_rudevices", "--app-home", str(tmp_path)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "sova_rudevices" in out
    assert "note:" in out


def test_evals_fetch_corpus_bad_alias() -> None:
    with patch(
        "jazz_scribe.selftest.external_corpora.resolve_sova_alias",
        side_effect=KeyError("nope"),
    ):
        # KeyError message formatting in cli uses {exc}
        rc = main(["evals", "fetch-corpus", "unknown"])
    assert rc == 2


def test_evals_hillclimb_mocked(tmp_path: Path, capsys) -> None:
    hc = SimpleNamespace(
        lever="glossary_hotwords",
        winner_value="on",
        significant=True,
        improvement=0.05,
        touches_customer_default=True,
        golden_ok=True,
    )
    with patch("jazz_scribe.selftest.evals_hillclimb.run_hillclimb", return_value=hc):
        rc = main(["evals", "hillclimb", "--out-dir", str(tmp_path / "hc")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "hillclimb" in out
    assert "customer defaults" in out


def test_evals_loop_smoke_mocked(tmp_path: Path, capsys) -> None:
    corpus = SimpleNamespace(corpus_id="smoke_ru", tier=0, wer=0.0, cer=0.0, pass_=True)
    result = SimpleNamespace(
        run_id="r1",
        pass_=True,
        target_tier=0,
        corpora=[corpus],
        report_path=tmp_path / "report.json",
        jev={"skipped": True, "skip_reason": "no key"},
    )
    with patch(
        "jazz_scribe.selftest.evals_loop.run_evals_loop",
        return_value=(result, 0, {"ok": True, "promote_event": None, "regressions": []}),
    ):
        rc = main(
            [
                "evals",
                "loop",
                "--smoke",
                "--no-update-state",
                "--analyze",
                "--out-dir",
                str(tmp_path / "out"),
            ]
        )
    assert rc == 0
    out = capsys.readouterr().out
    assert "evals loop" in out
    assert "jev skipped" in out
    assert "analysis ok=" in out


def test_selftest_dual_join_mocked(tmp_path: Path, capsys) -> None:
    result = SimpleNamespace(
        ok=True,
        room_created=True,
        roster_names=["a", "b"],
        exit_code=0,
        raw={"ok": True},
    )
    with patch("jazz_scribe.selftest.dual_join.run_dual_join", return_value=result):
        rc = main(
            [
                "selftest-dual-join",
                "--out-dir",
                str(tmp_path / "dj"),
                "--app-home",
                str(tmp_path),
            ]
        )
    assert rc == 0
    assert (tmp_path / "dj" / "dual-join.json").is_file()
    assert "dual-join ok=True" in capsys.readouterr().out


def test_serve_ingest_protocol_write_failure(tmp_path: Path, capsys) -> None:
    server = MagicMock()

    def _sleep(_s):
        raise KeyboardInterrupt

    with (
        patch("jazz_scribe.cli.serve_ingest", return_value=(server, MagicMock())),
        patch("jazz_scribe.cli.time.sleep", side_effect=_sleep),
        patch("jazz_scribe.cli._write_protocol", side_effect=RuntimeError("boom")),
    ):
        rc = main(
            [
                "serve-ingest",
                "--meetings-root",
                str(tmp_path / "m"),
                "--meeting-id",
                "x",
                "--asr",
                "mock",
            ]
        )
    assert rc == 0
    captured = capsys.readouterr()
    assert (
        "protocol_write_skipped" in captured.err
        or "Protocol write skipped" in captured.out
        or "Протокол не записан" in captured.err
    )


def test_live_invokes_write_protocol_callback(tmp_path: Path) -> None:
    called = {}

    def fake_run_live(**kwargs):
        store = MagicMock()
        store.protocol_md_path = tmp_path / "p.md"
        kwargs["write_protocol_fn"](store, provider="none")
        called["ok"] = True
        return 0

    with patch("jazz_scribe.live.run_live", side_effect=fake_run_live):
        with patch("jazz_scribe.cli._write_protocol") as wp:
            rc = main(["live", "--mock", "--app-home", str(tmp_path)])
    assert rc == 0
    assert called.get("ok")
    assert wp.called
