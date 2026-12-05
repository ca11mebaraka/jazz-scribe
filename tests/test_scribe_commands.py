from __future__ import annotations

import time

from jazz_scribe.scribe_commands import (
    DISCLOSURE_ANY_WARNING,
    REPLY_DENIED,
    REPLY_DENIED_HINT,
    REPLY_LEAVE_CONFIRM,
    REPLY_LEAVE_PROMPT,
    REPLY_PAUSE,
    REPLY_RESUME,
    REPLY_UNKNOWN,
    ChatCommandsConfig,
    ScribeCommandHandler,
    check_acl,
    denied_reply_text,
    disclosure_with_any_warning,
    is_operators_any_token,
    normalize_display_name,
    parse_scribe_command,
)


def test_parse_known_commands() -> None:
    assert parse_scribe_command("/scribe pause").command == "pause"
    assert parse_scribe_command("  /Scribe Resume  ").command == "resume"
    assert parse_scribe_command("/scribe status").command == "status"
    assert parse_scribe_command("/scribe leave").command == "leave"
    assert parse_scribe_command("/scribe leave confirm").command == "leave_confirm"


def test_parse_rejects_non_commands() -> None:
    assert parse_scribe_command("pause") is None
    assert parse_scribe_command("скрайб pause") is None
    assert parse_scribe_command("please /scribe pause") is None
    assert parse_scribe_command("⏸ Запись на паузе.") is None


def test_parse_unknown() -> None:
    p = parse_scribe_command("/scribe dance")
    assert p is not None
    assert p.command == "unknown"


def test_normalize_display_name() -> None:
    assert normalize_display_name("  Николай  ") == normalize_display_name("николай")
    assert normalize_display_name("A   B") == "a b"


def test_acl_whitelist_by_name() -> None:
    cfg = ChatCommandsConfig(allow="whitelist", whitelist_names=["Николай"])
    ok, _ = check_acl(cfg, participant_id=None, participant_name=" николай ")
    assert ok
    bad, reason = check_acl(cfg, participant_id=None, participant_name="Гость")
    assert not bad
    assert reason == "not_whitelisted"


def test_acl_whitelist_by_id() -> None:
    cfg = ChatCommandsConfig(allow="whitelist", whitelist_ids=["u-1"])
    ok, _ = check_acl(cfg, participant_id="u-1", participant_name="X")
    assert ok


def test_acl_any_and_owner() -> None:
    any_cfg = ChatCommandsConfig(allow="any")
    assert check_acl(any_cfg, participant_id="x", participant_name="Y")[0]
    owner_cfg = ChatCommandsConfig(allow="owner", owner_names=["Host"])
    assert check_acl(owner_cfg, participant_id=None, participant_name="host", role=None)[0]
    assert check_acl(owner_cfg, participant_id="p", participant_name="Other", role="owner")[0]
    assert not check_acl(owner_cfg, participant_id="p", participant_name="Other")[0]


def test_handler_deny_and_accept() -> None:
    h = ScribeCommandHandler(
        ChatCommandsConfig(allow="whitelist", whitelist_names=["Алиса"])
    )
    denied = h.handle("/scribe pause", participant_id="b", participant_name="Боб")
    assert denied is not None
    assert denied.accepted is False
    assert denied.reply_text == REPLY_DENIED
    ok = h.handle("/scribe pause", participant_id="a", participant_name="Алиса")
    assert ok is not None
    assert ok.accepted is True
    assert ok.effect == "pause"
    assert ok.reply_text == REPLY_PAUSE


def test_handler_deny_empty_whitelist_includes_env_hint() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="whitelist"))
    denied = h.handle("/scribe status", participant_id="g", participant_name="Николай")
    assert denied is not None
    assert denied.accepted is False
    assert denied.reason == "not_whitelisted"
    assert denied.reply_text == REPLY_DENIED_HINT
    assert "JAZZ_SCRIBE_OPERATORS" in (denied.reply_text or "")


def test_denied_reply_text_helpers() -> None:
    assert denied_reply_text(operators_configured=False) == REPLY_DENIED_HINT
    assert denied_reply_text(operators_configured=True) == REPLY_DENIED


def test_config_from_environ_operators() -> None:
    cfg = ChatCommandsConfig.from_environ(
        {
            "JAZZ_SCRIBE_OPERATORS": "Николай, Антон",
            "JAZZ_SCRIBE_OPERATOR_IDS": "id-1",
        }
    )
    assert cfg.whitelist_names == ["Николай", "Антон"]
    assert cfg.whitelist_ids == ["id-1"]
    ok, _ = check_acl(cfg, participant_id=None, participant_name="николай")
    assert ok


def test_config_resolve_merges_env() -> None:
    cfg = ChatCommandsConfig.resolve(
        mapping={"chat": {"commands": {"whitelist_names": ["Алиса"]}}},
        environ={"JAZZ_SCRIBE_OPERATORS": "Николай"},
    )
    assert "Алиса" in cfg.whitelist_names
    assert "Николай" in cfg.whitelist_names


def test_operators_star_means_any() -> None:
    assert is_operators_any_token("*")
    assert is_operators_any_token("ANY")
    assert not is_operators_any_token("Николай")
    cfg = ChatCommandsConfig.from_environ({"JAZZ_SCRIBE_OPERATORS": "*"})
    assert cfg.allow == "any"
    assert cfg.whitelist_names == []
    assert DISCLOSURE_ANY_WARNING in (cfg.disclosure_message or "")
    ok, _ = check_acl(cfg, participant_id="guest", participant_name="Николай", role="member")
    assert ok
    h = ScribeCommandHandler(cfg)
    decision = h.handle("/scribe status", participant_id="g", participant_name="Гость")
    assert decision is not None
    assert decision.accepted is True
    assert decision.effect == "status"


def test_command_allow_any_equiv() -> None:
    cfg = ChatCommandsConfig.resolve(
        environ={"JAZZ_SCRIBE_COMMAND_ALLOW": "any"},
    )
    assert cfg.allow == "any"
    assert DISCLOSURE_ANY_WARNING in disclosure_with_any_warning(allow="any")


def test_operators_star_default_off() -> None:
    cfg = ChatCommandsConfig.resolve(environ={})
    assert cfg.allow == "whitelist"
    assert cfg.whitelist_names == []
    assert DISCLOSURE_ANY_WARNING not in (cfg.disclosure_message or "")


def test_handler_ignores_bot_self() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    h.bot_id = "bot-1"
    assert (
        h.handle("/scribe pause", participant_id="bot-1", participant_name="X") is None
    )
    assert (
        h.handle(
            "/scribe pause",
            participant_id="other",
            participant_name="Протоколист (запись)",
        )
        is None
    )


def test_leave_confirm_ttl() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any", leave_confirm_ttl_seconds=60))
    t0 = time.monotonic()
    prompt = h.handle("/scribe leave", participant_id="a", participant_name="A", now=t0)
    assert prompt is not None
    assert prompt.reply_text == REPLY_LEAVE_PROMPT
    confirm = h.handle(
        "/scribe leave confirm", participant_id="a", participant_name="A", now=t0 + 10
    )
    assert confirm is not None
    assert confirm.accepted is True
    assert confirm.effect == "leave"
    assert confirm.reply_text == REPLY_LEAVE_CONFIRM


def test_leave_confirm_expires() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any", leave_confirm_ttl_seconds=60))
    t0 = time.monotonic()
    h.handle("/scribe leave", participant_id="a", participant_name="A", now=t0)
    expired = h.handle(
        "/scribe leave confirm",
        participant_id="a",
        participant_name="A",
        now=t0 + 61,
    )
    assert expired is not None
    assert expired.accepted is False
    assert expired.reason == "leave_confirm_expired"
    assert expired.reply_text == REPLY_LEAVE_PROMPT


def test_leave_confirm_wrong_actor() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    t0 = time.monotonic()
    h.handle("/scribe leave", participant_id="a", participant_name="A", now=t0)
    other = h.handle(
        "/scribe leave confirm", participant_id="b", participant_name="B", now=t0 + 1
    )
    assert other is not None
    assert other.accepted is False


def test_resume_and_unknown_replies() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    r = h.handle("/scribe resume", participant_id="a", participant_name="A")
    assert r is not None
    assert r.reply_text == REPLY_RESUME
    u = h.handle("/scribe foo", participant_id="a", participant_name="A")
    assert u is not None
    assert u.reply_text == REPLY_UNKNOWN


def test_status_includes_state() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    s = h.handle(
        "/scribe status",
        participant_id="a",
        participant_name="A",
        recording_state="paused",
        uptime_seconds=12.5,
        participant_count=3,
        chat_source="mock",
    )
    assert s is not None
    assert "paused" in (s.reply_text or "")
    assert "чат=mock" in (s.reply_text or "")


def test_config_from_mapping() -> None:
    cfg = ChatCommandsConfig.from_mapping(
        {
            "chat": {
                "enabled": True,
                "commands": {
                    "allow": "whitelist",
                    "whitelist_names": ["Николай"],
                    "leave_confirm_ttl_seconds": 30,
                },
            },
            "bot": {"display_name": "Протоколист (запись)"},
        }
    )
    assert cfg.leave_confirm_ttl_seconds == 30
    assert cfg.whitelist_names == ["Николай"]
    assert cfg.bot_display_name == "Протоколист (запись)"
