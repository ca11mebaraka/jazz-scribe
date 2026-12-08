"""Guard: the portable runtime must not silently drift between releases.

Background
----------
The portable zip is assembled by ``scripts/package-windows.ps1`` from unpinned
ranges in ``pyproject.toml`` (e.g. ``huggingface_hub>=0.23``). ``huggingface_hub``
declares ``hf_xet`` with no upper bound, so the packaged binary is whatever PyPI
published most recently.

That bit us on the 0.1.31 build: ``hf_xet`` 1.8.2 was published 2026-12-08 18:25
MSK, the release job ran at 19:19, and ``hf_xet.pyd`` went 9512960 -> 10208256
bytes. The O4 gate refused the logic package with "runtime lineage changed" even
though no project code had changed — a rebuild of the *same* commit produced a
different runtime.

A non-reproducible runtime means the logic channel silently dies (a full download
is forced every rebuild), two zips from one commit are not byte-identical, and a
supply-chain change can enter a release with no code review at all.

Second trap, learned the hard way: pinning must go through ``pip -c`` constraints,
NOT ``pip install pkg==X``. An explicit install marks the package as directly
requested, so pip writes ``dist-info/requested`` and extends ``dist-info/RECORD``.
Both are runtime files, so the fingerprint drifts anyway — the next release failed
with ``only_in_current=requested`` and ``size_changed=record 701 -> 788`` while the
binary was correct.

These tests are static so they run on every platform without installing anything.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-windows.ps1"
CONSTRAINTS = REPO / "requirements" / "portable-constraints.txt"
PINS = REPO / "requirements" / "portable-asr.txt"

# Packages observed to float through a `>=` transitive dependency and to change
# the runtime fingerprint when they publish a new binary.
FLOATING_PACKAGES = ("hf_xet",)


def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path} to exist"
    return path.read_text(encoding="utf-8", errors="replace")


def test_constraints_file_pins_floating_packages() -> None:
    text = _read(CONSTRAINTS)
    for pkg in FLOATING_PACKAGES:
        pins = re.findall(rf"^{re.escape(pkg)}\s*==\s*([^\s#]+)", text, re.MULTILINE)
        assert pins, (
            f"{pkg} must be pinned with '==' in requirements/portable-constraints.txt; "
            "an unpinned range makes every portable rebuild a different runtime and "
            "silently breaks the logic update channel"
        )
        assert len(pins) == 1, f"multiple {pkg} pins in portable-constraints.txt: {pins}"


def test_packager_uses_constraints_not_explicit_install() -> None:
    """Pinning must go through `pip -c`, never `pip install pkg==X`.

    An explicit install writes dist-info/requested + extends dist-info/RECORD,
    which are runtime files the fingerprint counts — the gate then fails with
    `only_in_current=requested` even though the pinned binary is correct.
    """
    text = _read(PACKAGER)
    assert "portable-constraints.txt" in text, (
        "package-windows.ps1 must pass requirements/portable-constraints.txt to "
        "pip via -c so floating packages stay transitive and pinned"
    )
    assert re.search(r"pip install[^\n]*-c \$ConstraintsFile", text), (
        "the ASR install must use `pip install ... -c $ConstraintsFile`"
    )
    for pkg in FLOATING_PACKAGES:
        # No direct install of the floating package anywhere in the packager.
        assert not re.search(rf'-m pip install[^\n]*"{re.escape(pkg)}=', text), (
            f"{pkg} must not be installed explicitly in package-windows.ps1: that "
            "writes dist-info/requested and shifts the runtime fingerprint"
        )


def test_constraints_mention_every_floating_package() -> None:
    """The documented pin lists must not drift apart."""
    constraints = _read(CONSTRAINTS)
    asr = _read(PINS)
    for pkg in FLOATING_PACKAGES:
        assert re.search(rf"^{re.escape(pkg)}\s*==", constraints, re.MULTILINE), (
            f"{pkg} missing from portable-constraints.txt"
        )
        assert "portable-constraints.txt" in asr, (
            "requirements/portable-asr.txt must point at the constraints file so a "
            "human updating pins finds both places"
        )


def test_torch_pins_still_present() -> None:
    """CPU torch pins are load-bearing (CUDA wheels would blow the zip budget)."""
    text = _read(PINS)
    for pin in ("torch==2.5.1", "torchaudio==2.5.1"):
        assert pin in text, f"portable-asr.txt lost {pin}"
