/**
 * Normalize SaluteJazz Web SDK participant bot / locality flags for bridge events.
 *
 * SDK @26.11.23 types (`JazzRoomParticipant`):
 * - Users: no `bot` field (`bot?: undefined`).
 * - Bots: `bot: { type: string }` (public). Wire/internal form may use
 *   `type: "bot"` + `botType` before `participantToJazzRoomParticipant`.
 * - Participants do **not** expose `isLocal`; locality comes from
 *   `room.localParticipant` (id compare). Media sources have `isLocal: boolean`.
 *
 * createSdkToken joins typically leave `bot` unset → sdkBot null; we still mark
 * the local scribe with bot/scribeLocal/isLocal for our pipeline + disclosure name.
 */

/**
 * @param {object | null | undefined} p
 * @returns {{ type: string } | null}
 */
export function resolveSdkBot(p) {
  if (!p || typeof p !== "object") return null;

  const raw = p.bot;
  if (raw != null && raw !== false) {
    if (typeof raw === "object") {
      const type =
        typeof raw.type === "string" && raw.type.length > 0 ? raw.type : "bot";
      return { type };
    }
    if (typeof raw === "string" && raw.length > 0) return { type: raw };
    if (raw === true) return { type: "bot" };
  }

  // Renamed / pre-normalize wire shapes (if they ever surface on room events).
  if (p.type === "bot") {
    const type =
      typeof p.botType === "string" && p.botType.length > 0 ? p.botType : "bot";
    return { type };
  }
  if (typeof p.botType === "string" && p.botType.length > 0) {
    return { type: p.botType };
  }

  return null;
}

/**
 * Durable identity across reconnects when the SDK exposes one.
 * Guests / createSdkToken rooms often omit these — roster then falls back
 * to normalized display-name merge after leave→join (#254).
 *
 * @param {object | null | undefined} p
 * @returns {string | null}
 */
export function resolveStableIdentity(p) {
  if (!p || typeof p !== "object") return null;
  const user = p.user && typeof p.user === "object" ? p.user : null;
  const candidates = [
    p.identity,
    p.userId,
    p.user_id,
    p.sub,
    p.accountId,
    p.externalId,
    user?.id,
    user?.userId,
    user?.sub,
    user?.identity,
  ];
  for (const c of candidates) {
    if (typeof c === "string" && c.trim()) return c.trim();
  }
  return null;
}

/**
 * @param {object | null | undefined} p
 * @param {{ local?: boolean }} [extra]
 */
export function participantSnapshot(p, extra = {}) {
  if (!p) return null;
  const sdkBot = resolveSdkBot(p);
  const local = extra.local === true;
  // Prefer real SDK bot flag when present; always mark local scribe as bot.
  const bot = sdkBot != null || local ? true : null;
  const identity = resolveStableIdentity(p);
  return {
    id: p.id,
    name: p.name,
    role: p.role,
    isGuest: p.isGuest,
    bot,
    sdkBot,
    scribeLocal: local,
    // Alias for consumers expecting media-source naming; not an SDK participant field.
    isLocal: local,
    local,
    identity,
    userId: typeof p.userId === "string" && p.userId.trim() ? p.userId.trim() : null,
  };
}
