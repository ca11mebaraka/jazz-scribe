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

Two traps, both learned by failing the gate twice:

1. Pin through ``pip -c`` constraints, NOT ``pip install pkg==X``. An explicit
   install marks the package as directly requested, so pip writes
   ``dist-info/requested`` and extends ``dist-info/RECORD``. Both are runtime
   files, so the fingerprint drifts anyway (``only_in_current=requested``,
   ``size_changed=record 701 -> 788``).

2. Only genuinely *transitive* packages belong in the constraints file. Adding a
   package that the script already installs explicitly (``numpy``) removes its
   ``requested`` marker and drifts the other way
   (``only_in_base: numpy-1.26.4.dist-info/requested``).

These tests are static so they run on every platform without installing anything.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-windows.ps1"
CONSTRAINTS = REPO / "requirements" / "portable-constraints.txt"
PINS = REPO / "requirements" / "portable-asr.txt"

# Packages observed to float in as transitive deps and to change the runtime
# fingerprint when they publish a new binary.
FLOATING_PACKAGES = ("hf_xet",)

# Packages the packager installs explicitly on purpose. Pinning these via
# constraints would strip their dist-info/requested marker and drift the
# fingerprint in the opposite direction.
EXPLICITLY_INSTALLED = ("numpy",)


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


def test_constraints_do_not_pin_explicitly_installed_packages() -> None:
    """A package installed explicitly must stay OUT of the constraints file.

    The explicit ``pip install`` is what writes its ``dist-info/requested``
    marker in the shipped builds; suppressing that via constraints makes the
    fingerprint drift (observed: ``only_in_base: numpy-1.26.4.dist-info/requested``).
    """
    text = _read(CONSTRAINTS)
    for pkg in EXPLICITLY_INSTALLED:
        offenders = re.findall(rf"^{re.escape(pkg)}\s*[=<>!]", text, re.MULTILINE)
        assert not offenders, (
            f"{pkg} must not be pinned in portable-constraints.txt: package-windows.ps1 "
            "installs it explicitly to force the NumPy 1.x ABI, and that explicit step "
            "is what produces its dist-info/requested marker in the shipped runtime. "
            "Constraining it removes the marker and fails the O4 gate."
        )


def test_packager_uses_constraints_not_explicit_install() -> None:
    """Floating packages must be pinned via `pip -c`, never installed explicitly."""
    text = _read(PACKAGER)
    assert "portable-constraints.txt" in text, (
        "package-windows.ps1 must pass requirements/portable-constraints.txt to pip "
        "via -c so floating packages stay transitive and pinned"
    )
    assert re.search(r"pip install[^\n]*-c \$ConstraintsFile", text), (
        "the ASR install must use `pip install ... -c $ConstraintsFile`"
    )
    for pkg in FLOATING_PACKAGES:
        assert not re.search(rf'-m pip install[^\n]*"{re.escape(pkg)}=', text), (
            f"{pkg} must not be installed explicitly in package-windows.ps1: that "
            "writes dist-info/requested and shifts the runtime fingerprint"
        )


def test_pins_are_discoverable_from_the_asr_requirements_file() -> None:
    """A human updating pins must find both places from one of them."""
    asr = _read(PINS)
    for pkg in FLOATING_PACKAGES:
        assert "portable-constraints.txt" in asr, (
            f"requirements/portable-asr.txt must point at portable-constraints.txt so "
            f"the {pkg} pin is discoverable from both requirement files"
        )


def test_torch_pins_still_present() -> None:
    """CPU torch pins are load-bearing (CUDA wheels would blow the zip budget)."""
    text = _read(PINS)
    for pin in ("torch==2.5.1", "torchaudio==2.5.1"):
        assert pin in text, f"portable-asr.txt lost {pin}"
