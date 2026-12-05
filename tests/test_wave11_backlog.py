"""Wave 11: small backlog UX + run_meta latency docs coverage."""

from __future__ import annotations

from jazz_scribe.live import format_live_asr_line


def test_format_live_asr_line_record_only_hint() -> None:
    assert "только запись WAV" in format_live_asr_line("none", "balanced")
    assert "только запись WAV" in format_live_asr_line("record_only", "fast")
    assert "только запись WAV" not in format_live_asr_line("mock", "fast")
    assert format_live_asr_line("auto", "balanced").startswith("  asr=auto")
