"""Unit tests for scripts/measure_rss_components.py (task #29 / issue #52)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = ROOT / "scripts" / "measure_rss_components.py"


def _load_mod():
    import sys

    name = "measure_rss_components"
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    # dataclasses need the module registered before @dataclass runs
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def m():
    return _load_mod()


def test_queue_pcm_nbytes_mono_120s(m) -> None:
    # 120 s × 48000 × 1 × 2 = 11_520_000
    assert m.queue_pcm_nbytes(seconds=120.0, channels=1) == 11_520_000


def test_queue_pcm_nbytes_clamps_negative(m) -> None:
    assert m.queue_pcm_nbytes(seconds=-1.0, channels=0) == 0


def test_classify_node_and_chromium(m) -> None:
    bridge = m.ProcessRss(
        pid=1,
        name="node.exe",
        rss_mb=10.0,
        cmdline=r"C:\jazz-scribe\runtime\node\node.exe bridge\browser\join_host.bundle.js",
    )
    ambient = m.ProcessRss(
        pid=4,
        name="node",
        rss_mb=100.0,
        cmdline="/exec-daemon/node /exec-daemon/index.js serve",
    )
    chrome = m.ProcessRss(
        pid=2, name="chrome.exe", rss_mb=200.0, cmdline="C:\\chrome.exe --type=renderer"
    )
    python = m.ProcessRss(pid=3, name="python.exe", rss_mb=50.0, cmdline="python.exe -m jazz")
    assert m.classify_process(bridge) == "node_bridge"
    assert m.classify_process(ambient) is None
    assert m.classify_process(chrome) == "chromium"
    assert m.classify_process(python) is None


def test_sum_rss_by_role_aggregates(m) -> None:
    procs = [
        m.ProcessRss(
            pid=10,
            name="node",
            rss_mb=12.5,
            cmdline="/app/runtime/node join_host.bundle.js",
        ),
        m.ProcessRss(
            pid=11,
            name="node",
            rss_mb=7.5,
            cmdline="/app/runtime/node bridge/server.js",
        ),
        m.ProcessRss(
            pid=12,
            name="node",
            rss_mb=999.0,
            cmdline="/exec-daemon/node serve",
        ),
        m.ProcessRss(pid=20, name="chromium", rss_mb=100.0, cmdline="chromium --headless"),
        m.ProcessRss(pid=21, name="chrome", rss_mb=None, cmdline="chrome"),
    ]
    roles = m.sum_rss_by_role(procs, exclude_pids={999})
    assert roles["node_bridge"].rss_mb == pytest.approx(20.0)
    assert roles["chromium"].rss_mb == pytest.approx(100.0)
    assert "2 process" in roles["node_bridge"].note


def test_format_markdown_table_has_components(m) -> None:
    report = m.MeasureReport(
        host="h",
        os="Linux",
        platform="Linux",
        python="3.12",
        measured_at_utc="2026-01-01T00:00:00Z",
        host_ram={"total_mb": 1.0, "available_mb": 0.5},
        components=[
            m.ComponentSample(name="python_self", rss_mb=16.0, note="ok"),
            m.ComponentSample(name="queue_buffer", rss_mb=None, note="n/a"),
        ],
        stages={},
    )
    md = m.format_markdown_table(report)
    assert "| python_self | 16.0 |" in md
    assert "| queue_buffer | — |" in md


def test_run_measure_none_asr_returns_components(m) -> None:
    report = m.run_measure(queue_seconds=1.0, load_asr="none", settle_ms=0)
    names = [c.name for c in report.components]
    assert names == [
        "python_self",
        "queue_buffer",
        "asr_model",
        "node_bridge",
        "chromium",
    ]
    assert report.stages["baseline_python_mb"] is not None
    # 1s mono ≈ 0.09 MiB expected; delta should be near that (allow slack)
    q = next(c for c in report.components if c.name == "queue_buffer")
    assert q.detail["nbytes"] == m.queue_pcm_nbytes(seconds=1.0)
    assert q.rss_mb is not None
    assert q.rss_mb >= 0.0
    asr = next(c for c in report.components if c.name == "asr_model")
    assert asr.rss_mb is None
    assert "не загружался" in asr.note


def test_run_measure_mock_asr(m) -> None:
    report = m.run_measure(queue_seconds=0.5, load_asr="mock", settle_ms=0)
    asr = next(c for c in report.components if c.name == "asr_model")
    assert "MockAsrEngine" in asr.note
    # mock is tiny; delta may be 0.0
    assert asr.rss_mb is not None
    assert asr.rss_mb >= 0.0


def test_main_json_and_md_out(m, tmp_path: Path) -> None:
    json_out = tmp_path / "rss.json"
    md_out = tmp_path / "rss.md"
    rc = m.main(
        [
            "--queue-seconds",
            "0.25",
            "--load-asr",
            "none",
            "--settle-ms",
            "0",
            "--json-out",
            str(json_out),
            "--md-out",
            str(md_out),
        ]
    )
    assert rc == 0
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["host"]
    assert payload["os"]
    assert len(payload["components"]) == 5
    text = md_out.read_text(encoding="utf-8")
    assert "# RSS components" in text
    assert "| Компонент |" in text
