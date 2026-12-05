"""Dual-join harness helpers (#73) — unit tests without live SDK."""

from __future__ import annotations

import json

from jazz_scribe.selftest.dual_join import (
    decode_subprocess_bytes,
    load_early_dual_join_result,
    parse_dual_join_stdout,
    redact_secret_text,
    roster_has_disclosure,
    scrub_secrets,
)
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME, disclosure_names


def test_disclosure_names() -> None:
    speaker, scribe = disclosure_names()
    assert "Спикер" in speaker
    assert "Протоколист" in scribe


def test_roster_has_disclosure() -> None:
    assert roster_has_disclosure([SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME])
    assert not roster_has_disclosure([SPEAKER_DISPLAY_NAME, "Other"])


def test_scrub_secrets_strips_password() -> None:
    raw = {"ok": True, "password": "secret", "roomId": "abc", "nested": {"token": "x"}}
    clean = scrub_secrets(raw)
    dumped = json.dumps(clean)
    assert "secret" not in dumped
    assert clean["password_present"] is True
    assert "token_present" in clean["nested"]


def test_redact_secret_text_masks_psw_and_bearer() -> None:
    text = (
        "join https://salutejazz.ru/calls/abc?psw=SuperSecret99&x=1 "
        "Authorization: Bearer jev-token-value-12345 "
        "JAZZ_SDK_KEY=abcd1234efgh5678"
    )
    clean = redact_secret_text(text)
    assert "SuperSecret99" not in clean
    assert "jev-token-value-12345" not in clean
    assert "abcd1234efgh5678" not in clean
    assert "psw=***" in clean
    assert "Bearer ***" in clean
    assert "JAZZ_SDK_KEY=***" in clean


def test_parse_dual_join_stdout_json() -> None:
    payload = {"ok": True, "participants": [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME]}
    assert parse_dual_join_stdout(json.dumps(payload))["ok"] is True


def test_parse_dual_join_stdout_picks_last_json_line() -> None:
    text = "noise\n" + json.dumps({"ok": False}) + "\n" + json.dumps({"ok": True, "n": 1})
    assert parse_dual_join_stdout(text)["ok"] is True


def test_bridge_root_prefers_app_home(tmp_path) -> None:
    from jazz_scribe.selftest.dual_join import bridge_root

    (tmp_path / "bridge" / "scripts").mkdir(parents=True)
    assert bridge_root(tmp_path) == tmp_path / "bridge"


def test_decode_subprocess_bytes_replaces_cp1251_smart_quote() -> None:
    # Customer Windows noise: byte 0x93 (cp1251 / OEM curly quote) must not raise.
    raw = b"stage:same_room ok\n" + bytes([0x93]) + b" more\n"
    text = decode_subprocess_bytes(raw)
    assert "stage:same_room ok" in text
    assert "\ufffd" in text or " more" in text


def test_load_early_dual_join_result(tmp_path) -> None:
    assert load_early_dual_join_result(None) is None
    assert load_early_dual_join_result(tmp_path) is None
    payload = {
        "ok": True,
        "mode": "dual-join",
        "participants": [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        "emittedEarly": True,
    }
    (tmp_path / "dual-join-node-result.json").write_text(json.dumps(payload), encoding="utf-8")
    loaded = load_early_dual_join_result(tmp_path)
    assert loaded is not None
    assert loaded["ok"] is True
    assert loaded["mode"] == "dual-join"


def test_node_result_json_path_resolve_absolute(tmp_path) -> None:
    """Relative meetings/… artifacts must become absolute for Node cwd=bridge/."""
    from pathlib import Path

    from jazz_scribe.selftest.dual_join import node_result_json_path

    rel = Path("meetings") / "selftest-live-demo"
    abs_path = node_result_json_path(rel).resolve()
    assert abs_path.is_absolute()
    assert abs_path.name == "dual-join-node-result.json"
    assert abs_path.parent.name == "selftest-live-demo"
