"""Guard: the portable runtime must not silently drift between releases.

Background
----------
The portable zip is assembled by ``scripts/package-windows.ps1`` from unpinned
ranges in ``pyproject.toml`` (e.g. ``huggingface_hub>=0.23``). Transitive deps
such as ``hf_xet`` (no upper bound from ``huggingface_hub``) used to float to
whatever PyPI published last.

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

2. Only genuinely *transitive* (or non-explicit) packages belong in the
   constraints file. Adding a package that the script already installs
   explicitly (``numpy``, ``torch``, ``torchaudio``) can make the later
   explicit step a no-op and drop its ``requested`` marker
   (``only_in_base: numpy-1.26.4.dist-info/requested``).

Full freeze
-----------
``requirements/portable-freeze-0.1.31.txt`` is the ``pip freeze`` from the
successful v0.1.31 full portable build. ``portable-constraints.txt`` must pin
every freeze package except the explicitly installed set. Completeness is
checked statically (no network, no portable env) so it fails on PR metadata —
not only at release time. CI Linux ``importlib.metadata`` is *not* used: that
environment is not the Windows portable runtime and would be noisy.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-windows.ps1"
CONSTRAINTS = REPO / "requirements" / "portable-constraints.txt"
PINS = REPO / "requirements" / "portable-asr.txt"
FREEZE = REPO / "requirements" / "portable-freeze-0.1.31.txt"

# Packages observed to float as transitive deps and to change the runtime
# fingerprint when they publish a new binary.
FLOATING_PACKAGES = ("hf_xet",)

# Packages the packager installs explicitly on purpose. Pinning these via
# constraints would strip / prevent their dist-info/requested marker and drift
# the fingerprint. jazz-scribe is path-installed and never belongs in constraints.
EXPLICITLY_INSTALLED = ("numpy", "torch", "torchaudio", "jazz-scribe")


def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path} to exist"
    return path.read_text(encoding="utf-8", errors="replace")


def _normalize_name(name: str) -> str:
    """PEP 503-ish key: case-insensitive, ``_`` and ``.`` → ``-``."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse_freeze(text: str) -> dict[str, str | None]:
    """Map normalized name → version (None for VCS/path installs)."""
    out: dict[str, str | None] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if " @ " in line:
            name = line.split(" @ ", 1)[0].strip()
            out[_normalize_name(name)] = None
            continue
        if "==" not in line:
            continue
        name, ver = line.split("==", 1)
        out[_normalize_name(name)] = ver.strip()
    return out


def _parse_constraints_pins(text: str) -> dict[str, str]:
    """Map normalized name → exact ``==`` version from constraints."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*==\s*([^\s#]+)", line)
        if not m:
            continue
        out[_normalize_name(m.group(1))] = m.group(2)
    return out


def constraints_freeze_coverage(
    constraints_text: str,
    freeze_text: str,
    *,
    explicitly_installed: tuple[str, ...] = EXPLICITLY_INSTALLED,
) -> tuple[set[str], set[str]]:
    """Return (missing_from_constraints, extra_in_constraints).

    ``missing`` = freeze packages not covered by constraints or the explicit set.
    ``extra`` = constraint pins absent from the freeze etalon.
    """
    freeze = _parse_freeze(freeze_text)
    pins = _parse_constraints_pins(constraints_text)
    explicit = {_normalize_name(n) for n in explicitly_installed}

    missing: set[str] = set()
    for name in freeze:
        if name in explicit:
            continue
        if name not in pins:
            missing.add(name)

    extra = set(pins) - set(freeze)
    return missing, extra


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
        # Also catch PEP 503 alias (hf-xet style) for torch etc. — names are stable.
        offenders += re.findall(
            rf"^{re.escape(pkg.replace('_', '-'))}\s*[=<>!]", text, re.MULTILINE
        )
        assert not offenders, (
            f"{pkg} must not be pinned in portable-constraints.txt: package-windows.ps1 "
            "installs it explicitly (or path-installs jazz-scribe), and that explicit "
            "step is what produces its dist-info/requested marker in the shipped "
            "runtime. Constraining it can remove the marker and fail the O4 gate."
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
    # Both Whisper and GigaAM installs must honor the freeze constraints.
    assert len(re.findall(r"-c \$ConstraintsFile", text)) >= 2, (
        "package-windows.ps1 must pass -c $ConstraintsFile to both "
        "[asr-whisper] and [asr-gigaam] installs; otherwise GigaAM transitives float"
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
        assert "portable-freeze-0.1.31.txt" in asr, (
            "requirements/portable-asr.txt must point at the freeze etalon"
        )


def test_torch_pins_still_present() -> None:
    """CPU torch pins are load-bearing (CUDA wheels would blow the zip budget)."""
    text = _read(PINS)
    for pin in ("torch==2.5.1", "torchaudio==2.5.1"):
        assert pin in text, f"portable-asr.txt lost {pin}"


def test_freeze_etalon_exists_and_lists_expected_stack() -> None:
    text = _read(FREEZE)
    freeze = _parse_freeze(text)
    assert _normalize_name("hf-xet") in freeze or _normalize_name("hf_xet") in freeze
    assert freeze.get(_normalize_name("numpy")) == "1.26.4"
    assert freeze.get(_normalize_name("torch")) in {"2.5.1+cpu", "2.5.1"}
    assert freeze.get(_normalize_name("torchaudio")) in {"2.5.1+cpu", "2.5.1"}
    assert _normalize_name("jazz-scribe") in freeze


def test_constraints_cover_freeze_etalon() -> None:
    """Every freeze package is either constrained or explicitly installed.

    Chosen over importlib.metadata in CI: the Linux CI env is not the Windows
    portable runtime, so distribution() noise would hide real pin drift.
    Updating the freeze file is an intentional runtime-lineage change.
    """
    missing, extra = constraints_freeze_coverage(_read(CONSTRAINTS), _read(FREEZE))
    assert not missing, (
        "portable-constraints.txt missing freeze packages (add == pins or extend "
        f"EXPLICITLY_INSTALLED if package-windows.ps1 installs them explicitly): "
        f"{sorted(missing)}"
    )
    assert not extra, (
        "portable-constraints.txt has pins absent from portable-freeze-0.1.31.txt "
        f"(remove them or update the freeze etalon consciously): {sorted(extra)}"
    )


def test_constraints_freeze_coverage_negative_extra_and_missing() -> None:
    """Sanity: the coverage helper fails closed on extra / missing pins."""
    freeze = _read(FREEZE)
    constraints = _read(CONSTRAINTS)

    missing, extra = constraints_freeze_coverage(
        constraints + "\nnot-a-real-portable-pkg==0.0.1\n",
        freeze,
    )
    assert _normalize_name("not-a-real-portable-pkg") in extra
    assert not missing

    # Drop hf_xet from a copy of constraints → must be reported missing.
    stripped = "\n".join(
        ln
        for ln in constraints.splitlines()
        if not re.match(r"^hf[-_]?xet\s*==", ln.strip(), re.IGNORECASE)
    )
    missing, extra = constraints_freeze_coverage(stripped, freeze)
    assert _normalize_name("hf_xet") in missing
    assert not extra
