"""Disclosure display names and SDK identity for selftest dual-join."""

from __future__ import annotations

SPEAKER_DISPLAY_NAME = "Спикер (самотест)"
SCRIBE_DISPLAY_NAME = "Протоколист (запись)"

SPEAKER_SUB = "jazz-scribe-selftest-speaker"
SCRIBE_SUB = "jazz-scribe-selftest-scribe"

SPEAKER_ISS = SPEAKER_SUB
SCRIBE_ISS = SCRIBE_SUB


def disclosure_names() -> tuple[str, str]:
    return SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME
