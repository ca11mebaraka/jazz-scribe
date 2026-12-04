/**
 * SaluteJazz invite `?psw=` codec (same algorithm as the public web client).
 * Encodes/decodes between raw roomPassword and URL `psw` query value.
 * Never log inputs or outputs — callers must treat both as secrets.
 */

const PREFIX = "sberdevices-prefix";

export function encodeRoomPassword(password) {
  if (!password) return "";
  const len36 = password.length.toString(36);
  const chars = [];
  for (let i = 0; i < password.length || i < PREFIX.length; i++) {
    const a = password[i]
      ? password.charCodeAt(i)
      : password.charCodeAt(i % password.length);
    const s = PREFIX[i] ? PREFIX.charCodeAt(i) : "-".charCodeAt(0);
    chars.push(String.fromCharCode(a ^ s));
  }
  return encodeURI(btoa(len36 + chars.join(""))).replace(/=/g, "");
}

export function decodeRoomPsw(psw) {
  if (!psw) return "";
  let decoded = "";
  for (let pad = 0; pad < 3; pad++) {
    try {
      decoded = atob(decodeURI(psw + "=".repeat(pad)));
      break;
    } catch (err) {
      if (pad === 2) throw err;
    }
  }
  const length = parseInt(decoded[0] || "0", 36);
  decoded = decoded.slice(1);
  const out = [];
  for (let i = 0; i < length; i++) {
    const code = decoded.charCodeAt(i);
    const key = PREFIX[i] ? PREFIX.charCodeAt(i) : "-".charCodeAt(0);
    out.push(String.fromCharCode(code ^ key));
  }
  return out.join("");
}

/** True when value looks like invite `psw` (base64url-ish), not raw alnum password. */
export function looksLikeEncodedPsw(value) {
  if (!value || typeof value !== "string") return false;
  if (/[^a-zA-Z0-9]/.test(value)) return false; // raw passwords are [a-zA-Z0-9]+
  // Encoded psw is typically longer (26+) and round-trips through the codec.
  if (value.length < 16) return false;
  try {
    const raw = decodeRoomPsw(value);
    if (!raw || /[^a-zA-Z0-9]/.test(raw)) return false;
    return encodeRoomPassword(raw).replace(/=/g, "") === value.replace(/=/g, "");
  } catch {
    return false;
  }
}

export function resolveRoomPassword(rawOrPsw) {
  if (!rawOrPsw) return "";
  if (looksLikeEncodedPsw(rawOrPsw)) return decodeRoomPsw(rawOrPsw);
  return rawOrPsw;
}

/**
 * Parse invite URL → { roomId, password (raw), serverUrl }.
 * Accepts `/calls/<id>?psw=…` and `/<id>?psw=…`.
 */
export function parseRoomUrl(roomUrl) {
  const u = new URL(roomUrl);
  const parts = u.pathname.split("/").filter(Boolean);
  const roomId = parts[parts.length - 1] || "";
  const psw = u.searchParams.get("psw") || "";
  const password = psw ? resolveRoomPassword(psw) : "";
  return {
    roomId,
    password,
    serverUrl: u.origin,
  };
}
