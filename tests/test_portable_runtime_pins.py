"""Guard: the portable runtime must not silently drift between releases.

Background
----------
The portable zip is assembled by ``scripts/package-windows.ps1`` from unpinned
ranges in ``pyproject.toml`` (e.g. ``huggingface_hub>=0.23``). ``huggingface_hub``
declares ``hf_xet`` with no upper bound, so the packaged binary is whatever PyPI
published most recently.

That bit us on the 0.1.31 build: ``hf_xet`` 1.8.2 was published 2026-12-08 18:25
MSK, the release job ran at 19:19, and ``hf_xet.pyd`` went 9512960 -> 10208256
bytes. The O4 gate then refused the logic package with "runtime lineage changed"
even though no project code had changed — a rebuild of the *same* commit produced
a different runtime.

A non-reproducible runtime means:
  * the logic channel is silently unusable (full download forced every rebuild),
  * two zips from the same commit are not byte-identical,
  * a supply-chain change can enter a release with no code review at all.

So the packages that are known to float must be pinned in BOTH places: the
packaging script and ``requirements/portable-asr.txt``. These tests are static so
they run on every platform without installing anything.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-windows.ps1"
PINS = REPO / "requirements" / "portable-asr.txt"

# Packages observed to float through a `>=` transitive dependency and to change
# the runtime fingerprint when they publish a new binary.
FLOATING_PACKAGES = ("hf_xet",)


def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path} to exist"
    return path.read_text(encoding="utf-8", errors="replace")


def test_pin_file_pins_floating_packages() -> None:
    text = _read(PINS)
    for pkg in FLOATING_PACKAGES:
        pins = re.findall(rf"^{re.escape(pkg)}\s*==\s*([^\s#]+)", text, re.MULTILINE)
        assert pins, (
            f"{pkg} must be pinned with '==' in requirements/portable-asr.txt; "
            "an unpinned range makes every portable rebuild a different runtime "
            "and silently breaks the logic update channel"
        )
        assert len(pins) == 1, f"multiple {pkg} pins in portable-asr.txt: {pins}"


def test_packager_pins_floating_packages() -> None:
    text = _read(PACKAGER)
    for pkg in FLOATING_PACKAGES:
        # The packager must install an exact version, not a range.
        assert re.search(rf'"{re.escape(pkg)}==[0-9][^"]*"', text), (
            f"{pkg} must be installed with an exact '==' pin in "
            "scripts/package-windows.ps1; otherwise the packaged runtime follows "
            "whatever PyPI published last"
        )


def test_pin_file_and_packager_agree() -> None:
    """The two pin sources must not disagree — that is how drift starts."""
    pins_text = _read(PINS)
    pkg_text = _read(PACKAGER)
    for pkg in FLOATING_PACKAGES:
        from_file = re.search(rf"^{re.escape(pkg)}\s*==\s*([^\s#]+)", pins_text, re.MULTILINE)
        from_script = re.search(rf'"{re.escape(pkg)}==([^"]+)"', pkg_text)
        assert from_file and from_script, f"{pkg} pin missing in one of the two sources"
        assert from_file.group(1) == from_script.group(1), (
            f"{pkg} pin mismatch: requirements/portable-asr.txt says "
            f"{from_file.group(1)!r}, package-windows.ps1 says {from_script.group(1)!r}. "
            "The mirrored pins must match so the build and the documented "
            "requirement set describe the same runtime."
        )


def test_torch_pins_still_present() -> None:
    """CPU torch pins are load-bearing (CUDA wheels would blow the zip budget)."""
    text = _read(PINS)
    for pin in ("torch==2.5.1", "torchaudio==2.5.1"):
        assert pin in text, f"portable-asr.txt lost {pin}"
