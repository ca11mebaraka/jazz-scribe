"""Parse and authorize ``/scribe`` chat commands (pure module, no bridge I/O)."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

CommandName = Literal["pause", "resume", "status", "leave", "leave_confirm", "unknown"]
AllowMode = Literal["owner", "whitelist", "any"]

DEFAULT_PREFIX = "/scribe"
DEFAULT_LEAVE_CONFIRM_TTL_SECONDS = 60
DEFAULT_ALLOW: AllowMode = "whitelist"

# Primary portable override: comma-separated display names in .env
ENV_OPERATORS = "JAZZ_SCRIBE_OPERATORS"
ENV_OPERATOR_IDS = "JAZZ_SCRIBE_OPERATOR_IDS"
ENV_COMMAND_ALLOW = "JAZZ_SCRIBE_COMMAND_ALLOW"

REPLY_PAUSE = "⏸ Запись на паузе. /scribe resume — продолжить."
REPLY_RESUME = "▶ Запись возобновлена."
REPLY_LEAVE_PROMPT = "Для выхода отправьте: /scribe leave confirm"
REPLY_LEAVE_CONFIRM = "Выхожу из встречи. Протокол будет сохранён локально."
REPLY_DENIED = "Команда отклонена: нет прав."
REPLY_DENIED_HINT = (
    "Команда отклонена: нет прав. "
    "Разрешите оператора в .env рядом с jazz-scribe.cmd: "
    "JAZZ_SCRIBE_OPERATORS=Николай"
)
REPLY_UNKNOWN = "Неизвестная команда. Доступно: pause, resume, status, leave."
REPLY_RATE_LIMITED = (
    "Слишком много команд /scribe. Подождите немного и повторите "
    "(защита от спама)."
)

DEFAULT_DISCLOSURE = "Ведётся локальная транскрибация и сохранение чата для протокола."
DEFAULT_RATE_LIMIT_PER_MINUTE = 12
# Appended to first chat disclosure when allow=any / OPERATORS=*
DISCLOSURE_ANY_WARNING = (
    "⚠ Внимание: команды /scribe (включая leave) доступны любому участнику встречи; "
    "leave по-прежнему требует /scribe leave confirm."
)
LOG_ANY_WARNING = (
    "WARNING: /scribe allow=any (JAZZ_SCRIBE_OPERATORS=* or "
    "JAZZ_SCRIBE_COMMAND_ALLOW=any) — commands including leave are available to "
    "ALL participants; leave still needs confirm."
)


def _split_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def is_operators_any_token(raw: str | None) -> bool:
    """True for ``*`` / ``any`` — portable «все участники» operator mode."""
    token = (raw or "").strip().casefold()
    return token in {"*", "any"}


def denied_reply_text(*, operators_configured: bool) -> str:
    """Denial text; include .env hint when no operators are configured yet."""
    if operators_configured:
        return REPLY_DENIED
    return REPLY_DENIED_HINT


def disclosure_with_any_warning(
    *,
    allow: AllowMode,
    base: str | None = None,
) -> str:
    text = (base or DEFAULT_DISCLOSURE).strip()
    if allow == "any":
        return f"{text} {DISCLOSURE_ANY_WARNING}"
    return text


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
    disclosure_message: str | None = None
    # Soft anti-spam: accepted /scribe commands per participant per rolling minute.
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE

    def operators_configured(self) -> bool:
        """True when at least one allow-list / owner entry is set (or allow=any)."""
        if self.allow == "any":
            return True
        return bool(
            self.whitelist_names
            or self.whitelist_ids
            or self.owner_ids
            or self.owner_names
        )

    def with_disclosure(self) -> ChatCommandsConfig:
        """Ensure disclosure_message includes any-mode warning when needed."""
        msg = disclosure_with_any_warning(
            allow=self.allow,
            base=self.disclosure_message or DEFAULT_DISCLOSURE,
        )
        if msg == self.disclosure_message:
            return self
        return ChatCommandsConfig(
            enabled=self.enabled,
            store_private=self.store_private,
            prefix=self.prefix,
            leave_confirm_ttl_seconds=self.leave_confirm_ttl_seconds,
            allow=self.allow,
            whitelist_names=list(self.whitelist_names),
            whitelist_ids=list(self.whitelist_ids),
            owner_ids=list(self.owner_ids),
            owner_names=list(self.owner_names),
            bot_display_name=self.bot_display_name,
            disclosure_message=msg,
            rate_limit_per_minute=self.rate_limit_per_minute,
        )

    def merge_operators(
        self,
        *,
        names: list[str] | None = None,
        ids: list[str] | None = None,
        allow: AllowMode | None = None,
    ) -> ChatCommandsConfig:
        """Return a copy with extra operator names/ids (deduped, order preserved)."""
        merged_names = list(self.whitelist_names)
        for name in names or []:
            if name not in merged_names:
                merged_names.append(name)
        merged_ids = list(self.whitelist_ids)
        for pid in ids or []:
            if pid not in merged_ids:
                merged_ids.append(pid)
        return ChatCommandsConfig(
            enabled=self.enabled,
            store_private=self.store_private,
            prefix=self.prefix,
            leave_confirm_ttl_seconds=self.leave_confirm_ttl_seconds,
            allow=allow if allow is not None else self.allow,
            whitelist_names=merged_names,
            whitelist_ids=merged_ids,
            owner_ids=list(self.owner_ids),
            owner_names=list(self.owner_names),
            bot_display_name=self.bot_display_name,
            disclosure_message=self.disclosure_message,
            rate_limit_per_minute=self.rate_limit_per_minute,
        )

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
        ).with_disclosure()

    @classmethod
    def from_environ(cls, environ: dict[str, str] | None = None) -> ChatCommandsConfig:
        """Build config from process env (``.env`` loaded into os.environ by live).

        ``JAZZ_SCRIBE_OPERATORS`` — comma-separated display names (e.g. ``Николай``),
        or ``*`` / ``any`` for all participants (default off — empty whitelist).
        ``JAZZ_SCRIBE_OPERATOR_IDS`` — optional participant ids.
        ``JAZZ_SCRIBE_COMMAND_ALLOW`` — ``whitelist`` (default) | ``owner`` | ``any``.
        """
        env = environ if environ is not None else os.environ
        allow_raw = str(env.get(ENV_COMMAND_ALLOW, DEFAULT_ALLOW)).strip().lower()
        allow: AllowMode = (
            allow_raw if allow_raw in {"owner", "whitelist", "any"} else DEFAULT_ALLOW
        )
        ops_raw = (env.get(ENV_OPERATORS) or "").strip()
        if is_operators_any_token(ops_raw):
            allow = "any"
            names: list[str] = []
        else:
            names = _split_csv(ops_raw)
        ids = _split_csv(env.get(ENV_OPERATOR_IDS))
        from jazz_scribe.display_name import DEFAULT_BASE_NAME, canonical_bot_base_name

        bot = (
            canonical_bot_base_name((env.get("JAZZ_BOT_NAME") or "").strip())
            or DEFAULT_BASE_NAME
        )
        return cls(
            allow=allow,
            whitelist_names=names,
            whitelist_ids=ids,
            # owner mode: same env lists act as owner allow-list for portable use
            owner_names=list(names) if allow == "owner" else [],
            owner_ids=list(ids) if allow == "owner" else [],
            bot_display_name=bot,
        ).with_disclosure()

    @classmethod
    def resolve(
        cls,
        *,
        mapping: dict[str, Any] | None = None,
        environ: dict[str, str] | None = None,
    ) -> ChatCommandsConfig:
        """Merge optional TOML mapping with env operators (env names/ids always add)."""
        base = cls.from_mapping(mapping) if mapping else cls()
        env_cfg = cls.from_environ(environ)
        env = environ if environ is not None else os.environ
        allow: AllowMode = base.allow
        # Env allow mode wins when explicitly set, or OPERATORS=* / any.
        if ENV_COMMAND_ALLOW in env and str(env.get(ENV_COMMAND_ALLOW, "")).strip():
            allow = env_cfg.allow
        if env_cfg.allow == "any":
            allow = "any"
        bot_name = base.bot_display_name
        if env.get("JAZZ_BOT_NAME", "").strip():
            bot_name = env_cfg.bot_display_name
        if allow == "any":
            return cls(
                enabled=base.enabled,
                store_private=base.store_private,
                prefix=base.prefix,
                leave_confirm_ttl_seconds=base.leave_confirm_ttl_seconds,
                allow="any",
                whitelist_names=[],
                whitelist_ids=[],
                owner_ids=[],
                owner_names=[],
                bot_display_name=bot_name,
            ).with_disclosure()
        merged = base.merge_operators(
            names=env_cfg.whitelist_names,
            ids=env_cfg.whitelist_ids,
            allow=allow,
        )
        # Env operators always fill owner_* too so allow=owner (TOML or env) works
        # with the same JAZZ_SCRIBE_OPERATORS line.
        for name in env_cfg.whitelist_names:
            if name not in merged.owner_names:
                merged.owner_names.append(name)
        for pid in env_cfg.whitelist_ids:
            if pid not in merged.owner_ids:
                merged.owner_ids.append(pid)
        if bot_name != merged.bot_display_name:
            merged = ChatCommandsConfig(
                enabled=merged.enabled,
                store_private=merged.store_private,
                prefix=merged.prefix,
                leave_confirm_ttl_seconds=merged.leave_confirm_ttl_seconds,
                allow=merged.allow,
                whitelist_names=list(merged.whitelist_names),
                whitelist_ids=list(merged.whitelist_ids),
                owner_ids=list(merged.owner_ids),
                owner_names=list(merged.owner_names),
                bot_display_name=bot_name,
                disclosure_message=merged.disclosure_message,
            )
        return merged.with_disclosure()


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
    from jazz_scribe.display_name import canonical_bot_base_name

    # Mode prefixes / (пауза)|(выход) must not break bot-self detection.
    left = normalize_display_name(canonical_bot_base_name(participant_name))
    right = normalize_display_name(canonical_bot_base_name(bot_display_name))
    return bool(left) and left == right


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
        # Rolling window timestamps per participant_key (anti-spam).
        self._cmd_times: dict[str, list[float]] = {}
        self._lock = __import__("threading").Lock()

    def _rate_limited(self, key: str, *, now: float) -> bool:
        limit = int(self.config.rate_limit_per_minute or 0)
        if limit <= 0:
            return False
        window = 60.0
        with self._lock:
            times = [t for t in self._cmd_times.get(key, []) if now - t < window]
            if len(times) >= limit:
                self._cmd_times[key] = times
                return True
            times.append(now)
            self._cmd_times[key] = times
            return False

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
                reply_text=denied_reply_text(
                    operators_configured=self.config.operators_configured()
                ),
                effect="none",
            )

        key = participant_key(participant_id, participant_name)
        tnow = now if now is not None else time.monotonic()
        if self._rate_limited(key, now=tnow):
            return CommandDecision(
                parsed=parsed,
                accepted=False,
                reason="rate_limited",
                reply_text=REPLY_RATE_LIMITED,
                effect="none",
            )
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
