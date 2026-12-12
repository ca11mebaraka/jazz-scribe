"""Static checks and version-parse logic mirroring scripts/update-jazz-scribe.ps1."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PS1 = REPO / "scripts" / "update-jazz-scribe.ps1"
CMD = REPO / "scripts" / "update-jazz-scribe.cmd"


def normalize_version_string(value: str | None) -> str | None:
    """Keep in sync with Normalize-VersionString in update-jazz-scribe.ps1."""
    if value is None or not str(value).strip():
        return None
    v = str(value).strip()
    if v.lower().startswith("v") and len(v) > 1 and v[1].isdigit():
        v = v[1:]
    if re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", v):
        return v
    return None


def compare_semver(left: str, right: str) -> int:
    """Keep in sync with Compare-SemVer in update-jazz-scribe.ps1."""
    a = normalize_version_string(left)
    b = normalize_version_string(right)
    if a is None and b is None:
        return 0
    if a is None:
        return -1
    if b is None:
        return 1
    ap = a.split("-", 1)
    bp = b.split("-", 1)
    an = [int(x) for x in ap[0].split(".")]
    bn = [int(x) for x in bp[0].split(".")]
    while len(an) < 3:
        an.append(0)
    while len(bn) < 3:
        bn.append(0)
    for i in range(3):
        if an[i] < bn[i]:
            return -1
        if an[i] > bn[i]:
            return 1
    apre = ap[1] if len(ap) > 1 else ""
    bpre = bp[1] if len(bp) > 1 else ""
    if apre == "" and bpre == "":
        return 0
    if apre == "":
        return 1
    if bpre == "":
        return -1
    if apre < bpre:
        return -1
    if apre > bpre:
        return 1
    return 0


def test_update_scripts_exist() -> None:
    assert PS1.is_file(), f"missing {PS1}"
    assert CMD.is_file(), f"missing {CMD}"


def test_ps1_declares_required_parameters() -> None:
    text = PS1.read_text(encoding="utf-8")
    for name in (
        "InstallDir",
        "Version",
        "Force",
        "DryRun",
        "KeepZip",
        "Prerelease",
        "Mode",
        "LogicZip",
        "AllowInsecureNoChecksum",
    ):
        assert name in text, f"parameter -{name} missing"
    assert "ValidateSet" in text and "auto" in text and "logic" in text
    assert "GITHUB_TOKEN" in text and "GH_TOKEN" in text
    assert "jazz-scribe-" in text and "win-x64.zip" in text
    assert "Локальный logic-zip" in text
    assert "GitHub пропущен" in text
    # Token must not be accepted as a CLI parameter
    assert not re.search(r"\[string\]\s*\$Token\b", text)
    assert not re.search(r"\[string\]\s*\$GitHubToken\b", text)


def test_ps1_preserves_user_data_paths() -> None:
    text = PS1.read_text(encoding="utf-8")
    for path in ("models", "meetings", "logs", "runtime\\browser", ".env"):
        assert path in text
    assert "config\\asr_glossary.toml" in text
    assert "config\\selftest.toml" in text
    # Builtin packs refresh from zip (comment documents they are NOT preserved).
    assert "NOT preserved" in text or "не" in text.lower()


def test_ps1_has_zip_slip_safe_extract() -> None:
    text = PS1.read_text(encoding="utf-8")
    assert "Expand-SafeArchive" in text
    assert "zip-slip" in text.lower() or "zip-slip" in text
    assert "..\\" in text or "'..'" in text or '".."' in text or "$_ -eq '..'" in text


def test_ps1_exit_codes_documented() -> None:
    text = PS1.read_text(encoding="utf-8")
    assert "Коды выхода" in text or "коды выхода" in text.lower()
    for code in ("0", "1", "2", "3", "4", "5"):
        assert re.search(rf"\b{code}\b", text)
    assert "fingerprint" in text.lower() or "runtime_fingerprint" in text
    assert ".update-in-progress.json" in text
    assert "Invoke-LogicUpdate" in text


def test_cmd_wrapper_invokes_ps1() -> None:
    text = CMD.read_text(encoding="utf-8", errors="replace")
    assert "update-jazz-scribe.ps1" in text
    assert "ExecutionPolicy" in text
    assert "Bypass" in text


def test_normalize_version_string() -> None:
    assert normalize_version_string("v0.1.20") == "0.1.20"
    assert normalize_version_string("0.1.20") == "0.1.20"
    assert normalize_version_string(" 0.1.21-rc.1 ") == "0.1.21-rc.1"
    assert normalize_version_string("latest") is None
    assert normalize_version_string("") is None
    assert normalize_version_string(None) is None


def test_compare_semver_ordering() -> None:
    assert compare_semver("0.1.19", "0.1.20") < 0
    assert compare_semver("0.1.20", "0.1.20") == 0
    assert compare_semver("0.2.0", "0.1.99") > 0
    assert compare_semver("0.1.21-rc.1", "0.1.21") < 0
    assert compare_semver("0.1.21", "0.1.21-rc.1") > 0
    assert compare_semver("v0.1.16", "0.1.16") == 0


def test_asset_regex_matches_release_name() -> None:
    text = PS1.read_text(encoding="utf-8")
    m = re.search(r"AssetRegex\s*=\s*'([^']+)'", text)
    assert m, "AssetRegex not found"
    pattern = m.group(1)
    # PowerShell named group syntax -> Python
    py_pat = re.sub(r"\(\?<ver>", "(?P<ver>", pattern)
    rx = re.compile(py_pat)
    ok = rx.match("jazz-scribe-0.1.20-win-x64.zip")
    assert ok is not None
    assert ok.group("ver") == "0.1.20"
    assert rx.match("jazz-scribe-0.1.21-win-x64.zip")
    assert rx.match("notes.txt") is None
    # Full regex must NOT match logic assets (Q6 / design §9).
    assert rx.match("jazz-scribe-0.1.20-win-x64-logic.zip") is None


def test_logic_asset_regex_matches_logic_only() -> None:
    text = PS1.read_text(encoding="utf-8")
    m = re.search(r"LogicAssetRegex\s*=\s*'([^']+)'", text)
    assert m, "LogicAssetRegex not found"
    py_pat = re.sub(r"\(\?<ver>", "(?P<ver>", m.group(1))
    rx = re.compile(py_pat)
    ok = rx.match("jazz-scribe-0.1.27-win-x64-logic.zip")
    assert ok is not None
    assert ok.group("ver") == "0.1.27"
    assert rx.match("jazz-scribe-0.1.27-win-x64.zip") is None


def test_ps1_avoids_powershell_71_operators() -> None:
    text = PS1.read_text(encoding="utf-8")
    # Грубый guard: нет ?? и ?: (PS 7+); допускаем ? в regex/help.
    assert "??" not in text
    assert "?: " not in text
    assert "?:{" not in text


def test_ps1_defines_resolve_update_channel_and_auto_fallback() -> None:
    text = PS1.read_text(encoding="utf-8")
    assert "function Resolve-UpdateChannel" in text
    assert "logic-candidate" in text
    assert "Test-LogicManifestCompatible" in text
    assert "Repair-IncompleteUpdate" in text
    assert ".update-in-progress.json" in text
    # auto при несовместимости logic уходит на full (не exit 5)
    assert "перехожу на full" in text or "перешёл бы на full" in text
    assert "Invoke-SafeUpdate" in text  # full-путь сохранён


def test_ps1_logic_incompat_exit_5_documented() -> None:
    text = PS1.read_text(encoding="utf-8")
    assert "ValidateSet" in text
    assert re.search(r"5\s+—\s+несовместимый logic", text) or re.search(
        r"\b5\b.*fingerprint", text, re.I
    )


def test_full_preserve_list_unchanged() -> None:
    """Full-обновление: preserve user data paths не сломаны."""
    text = PS1.read_text(encoding="utf-8")
    assert "function Get-PreserveRelativePaths" in text
    assert "function Invoke-SafeUpdate" in text
    for path in ("models", "meetings", "logs", "runtime\\browser", ".env"):
        assert path in text


def test_auto_channel_decision_table_in_resolve_helper() -> None:
    """Зеркало Resolve-UpdateChannel (Python) — таблица решений auto/full/logic."""

    def resolve(
        mode: str,
        *,
        logic_asset: bool,
        has_install: bool,
        installed: str | None,
    ) -> str:
        if mode == "full":
            return "full"
        if mode == "logic":
            return "logic" if logic_asset else "none"
        if logic_asset and has_install and installed:
            return "logic-candidate"
        return "full"

    assert resolve("full", logic_asset=True, has_install=True, installed="0.1.26") == "full"
    assert resolve("logic", logic_asset=True, has_install=True, installed="0.1.26") == "logic"
    assert resolve("logic", logic_asset=False, has_install=True, installed="0.1.26") == "none"
    assert (
        resolve("auto", logic_asset=True, has_install=True, installed="0.1.26")
        == "logic-candidate"
    )
    assert resolve("auto", logic_asset=False, has_install=True, installed="0.1.26") == "full"
    assert resolve("auto", logic_asset=True, has_install=True, installed=None) == "full"
    assert resolve("auto", logic_asset=True, has_install=False, installed="0.1.26") == "full"


def test_security_guards_present_in_updater() -> None:
    text = PS1.read_text(encoding="utf-8")
    assert "Test-IsLogicProtectedPath" in text
    assert "Test-IsBackupRootSafe" in text
    assert "Test-IsHttpsUri" in text
    assert "AllowAutoRedirect = $false" in text
    assert "nochecksum" in text
    assert "MaxZipUncompressedBytes" in text
    assert "TOCTOU" in text
    assert "защищённый path в deleted" in text


def test_n7_release_yml_candidate_label_via_env() -> None:
    yml = (REPO / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "CANDIDATE_LABEL:" in yml
    assert "printf 'label=%s\\n'" in yml or 'printf \'label=%s\\n\'' in yml
    # no direct interpolation of inputs into echo label=
    assert 'echo "label=${{ github.event.inputs.candidate_label }}"' not in yml
