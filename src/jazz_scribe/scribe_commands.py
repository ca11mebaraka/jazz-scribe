"""Parse and authorize ``/scribe`` chat commands (pure module, no bridge I/O)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

CommandName = Literal["pause", "resume", "status", "leave", "leave_confirm", "unknown"]
AllowMode = Literal["owner", "whitelist", "any"]

DEFAULT_PREFIX = "/scribe"
DEFAULT_LEAVE_CONFIRM_TTL_SECONDS = 60
DEFAULT_ALLOW: AllowMode = "whitelist"

REPLY_PAUSE = "⏸ Запись на паузе. /scribe resume — продолжить."
REPLY_RESUME = "▶ Запись возобновлена."
REPLY_LEAVE_PROMPT = "Для выхода отправьте: /scribe leave confirm"
REPLY_LEAVE_CONFIRM = "Выхожу из встречи. Протокол будет сохранён локально."
REPLY_DENIED = "Команда отклонена: нет прав."
REPLY_UNKNOWN = "Неизвестная команда. Доступно: pause, resume, status, leave."


def normalize_display_name(name: str | None) -> str:
    if not name:
        return ""
    return re.sub(r"\s+", " ", name.strip()).casefold()


@dataclass(slots=True)
class ChatCommandsConfig:
    enabled: bool = True
    store_private: bool = False
    prefix: str = DEFAULT_PREFIX
    leave_confirm_ttl_seconds: int = DEFAULT_LEAVE_CONFIRM_TTL_SECONDS
    allow: AllowMode = DEFAULT_ALLOW
    whitelist_names: list[str] = field(default_factory=list)
    whitelist_ids: list[str] = field(default_factory=list)
    owner_ids: list[str] = field(default_factory=list)
    owner_names: list[str] = field(default_factory=list)
    bot_display_name: str = "Протоколист (запись)"

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None = None) -> ChatCommandsConfig:
        data = data or {}
        chat = data.get("chat") if isinstance(data.get("chat"), dict) else data
        commands = chat.get("commands") if isinstance(chat.get("commands"), dict) else {}
        allow_raw = str(commands.get("allow", DEFAULT_ALLOW)).strip().lower()
        allow: AllowMode = (
            allow_raw if allow_raw in {"owner", "whitelist", "any"} else DEFAULT_ALLOW
        )
        return cls(
            enabled=bool(chat.get("enabled", True)),
            store_private=bool(chat.get("store_private", False)),
            prefix=str(commands.get("prefix", DEFAULT_PREFIX) or DEFAULT_PREFIX),
            leave_confirm_ttl_seconds=int(
                commands.get("leave_confirm_ttl_seconds", DEFAULT_LEAVE_CONFIRM_TTL_SECONDS)
            ),
            allow=allow,
            whitelist_names=[str(x) for x in commands.get("whitelist_names", [])],
            whitelist_ids=[str(x) for x in commands.get("whitelist_ids", [])],
            owner_ids=[str(x) for x in commands.get("owner_ids", [])],
            owner_names=[str(x) for x in commands.get("owner_names", [])],
            bot_display_name=str(
                data.get("bot", {}).get("display_name")
                if isinstance(data.get("bot"), dict)
                else chat.get("bot_display_name", "Протоколист (запись)")
            ),
        )


@dataclass(slots=True)
class ParsedCommand:
    raw: str
    command: CommandName
    args: list[str]
    is_command: bool


@dataclass(slots=True)
class CommandDecision:
    parsed: ParsedCommand
    accepted: bool
    reason: str | None
    reply_text: str | None
    effect: str | None  # pause|resume|status|leave_prompt|leave|none


def parse_scribe_command(text: str, *, prefix: str = DEFAULT_PREFIX) -> ParsedCommand | None:
    """Return ParsedCommand if ``text`` is a /scribe command; else None.

    The whole message (trimmed) must start with the prefix. Bot replies that do
    not start with the prefix are never commands.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    pref = prefix.strip() or DEFAULT_PREFIX
    if not raw.lower().startswith(pref.lower()):
        return None
    rest = raw[len(pref) :].strip()
    if not rest:
        return ParsedCommand(raw=raw, command="unknown", args=[], is_command=True)
    parts = rest.split()
    head = parts[0].casefold()
    args = [a.casefold() for a in parts[1:]]
    if head == "pause" and not args:
        return ParsedCommand(raw=raw, command="pause", args=[], is_command=True)
    if head == "resume" and not args:
        return ParsedCommand(raw=raw, command="resume", args=[], is_command=True)
    if head == "status" and not args:
        return ParsedCommand(raw=raw, command="status", args=[], is_command=True)
    if head == "leave":
        if not args:
            return ParsedCommand(raw=raw, command="leave", args=[], is_command=True)
        if args == ["confirm"]:
            return ParsedCommand(
                raw=raw, command="leave_confirm", args=["confirm"], is_command=True
            )
        return ParsedCommand(raw=raw, command="unknown", args=parts[1:], is_command=True)
    return ParsedCommand(raw=raw, command="unknown", args=parts[1:], is_command=True)


def is_bot_self_message(
    *,
    participant_id: str | None,
    participant_name: str | None,
    bot_id: str | None,
    bot_display_name: str,
) -> bool:
    if bot_id and participant_id and participant_id == bot_id:
        return True
    return normalize_display_name(participant_name) == normalize_display_name(bot_display_name)


def check_acl(
    config: ChatCommandsConfig,
    *,
    participant_id: str | None,
    participant_name: str | None,
    role: str | None = None,
) -> tuple[bool, str | None]:
    if config.allow == "any":
        return True, None
    if config.allow == "owner":
        if role and role.casefold() == "owner":
            return True, None
        if participant_id and participant_id in config.owner_ids:
            return True, None
        norm = normalize_display_name(participant_name)
        if norm and norm in {normalize_display_name(n) for n in config.owner_names}:
            return True, None
        return False, "not_owner"
    # whitelist (default)
    if participant_id and participant_id in config.whitelist_ids:
        return True, None
    norm = normalize_display_name(participant_name)
    if norm and norm in {normalize_display_name(n) for n in config.whitelist_names}:
        return True, None
    return False, "not_whitelisted"


@dataclass
class LeaveConfirmState:
    participant_key: str | None = None
    expires_at_mono: float | None = None

    def arm(self, participant_key: str, ttl_seconds: int, *, now: float | None = None) -> None:
        self.participant_key = participant_key
        self.expires_at_mono = (now if now is not None else time.monotonic()) + ttl_seconds

    def clear(self) -> None:
        self.participant_key = None
        self.expires_at_mono = None

    def is_valid_for(self, participant_key: str, *, now: float | None = None) -> bool:
        if not self.participant_key or self.expires_at_mono is None:
            return False
        t = now if now is not None else time.monotonic()
        if t > self.expires_at_mono:
            self.clear()
            return False
        return self.participant_key == participant_key


def participant_key(participant_id: str | None, participant_name: str | None) -> str:
    if participant_id:
        return f"id:{participant_id}"
    return f"name:{normalize_display_name(participant_name)}"


def status_reply(
    *,
    recording_state: str,
    uptime_seconds: float | None = None,
    participant_count: int | None = None,
    chat_source: str = "unavailable",
) -> str:
    parts = [f"Статус: {recording_state}"]
    if uptime_seconds is not None:
        parts.append(f"uptime={int(uptime_seconds)}s")
    if participant_count is not None:
        parts.append(f"участников={participant_count}")
    parts.append(f"чат={chat_source}")
    return "; ".join(parts) + "."


class ScribeCommandHandler:
    """Stateful leave-confirm + ACL around the pure parser."""

    def __init__(self, config: ChatCommandsConfig | None = None) -> None:
        self.config = config or ChatCommandsConfig()
        self._leave = LeaveConfirmState()
        self.bot_id: str | None = None

    def handle(
        self,
        text: str,
        *,
        participant_id: str | None,
        participant_name: str | None,
        role: str | None = None,
        recording_state: str = "recording",
        uptime_seconds: float | None = None,
        participant_count: int | None = None,
        chat_source: str = "unavailable",
        now: float | None = None,
    ) -> CommandDecision | None:
        if not self.config.enabled:
            return None
        if is_bot_self_message(
            participant_id=participant_id,
            participant_name=participant_name,
            bot_id=self.bot_id,
            bot_display_name=self.config.bot_display_name,
        ):
            return None
        parsed = parse_scribe_command(text, prefix=self.config.prefix)
        if parsed is None:
            return None

        allowed, deny_reason = check_acl(
            self.config,
            participant_id=participant_id,
            participant_name=participant_name,
            role=role,
        )
        if not allowed:
            return CommandDecision(
                parsed=parsed,
                accepted=False,
                reason=deny_reason,
                reply_text=REPLY_DENIED,
                effect="none",
            )

        key = participant_key(participant_id, participant_name)
        if parsed.command == "pause":
            return CommandDecision(
                parsed=parsed, accepted=True, reason=None, reply_text=REPLY_PAUSE, effect="pause"
            )
        if parsed.command == "resume":
            return CommandDecision(
                parsed=parsed, accepted=True, reason=None, reply_text=REPLY_RESUME, effect="resume"
            )
        if parsed.command == "status":
            return CommandDecision(
                parsed=parsed,
                accepted=True,
                reason=None,
                reply_text=status_reply(
                    recording_state=recording_state,
                    uptime_seconds=uptime_seconds,
                    participant_count=participant_count,
                    chat_source=chat_source,
                ),
                effect="status",
            )
        if parsed.command == "leave":
            self._leave.arm(
                key, self.config.leave_confirm_ttl_seconds, now=now
            )
            return CommandDecision(
                parsed=parsed,
                accepted=True,
                reason=None,
                reply_text=REPLY_LEAVE_PROMPT,
                effect="leave_prompt",
            )
        if parsed.command == "leave_confirm":
            if not self._leave.is_valid_for(key, now=now):
                # Expired / wrong actor → treat as fresh leave prompt request.
                self._leave.arm(key, self.config.leave_confirm_ttl_seconds, now=now)
                return CommandDecision(
                    parsed=parsed,
                    accepted=False,
                    reason="leave_confirm_expired",
                    reply_text=REPLY_LEAVE_PROMPT,
                    effect="leave_prompt",
                )
            self._leave.clear()
            return CommandDecision(
                parsed=parsed,
                accepted=True,
                reason=None,
                reply_text=REPLY_LEAVE_CONFIRM,
                effect="leave",
            )
        return CommandDecision(
            parsed=parsed,
            accepted=False,
            reason="unknown_command",
            reply_text=REPLY_UNKNOWN,
            effect="none",
        )
