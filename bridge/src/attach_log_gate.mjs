/**
 * Gate bridge_status logs for attachAudio poll retries (#254).
 * Log poll hasStream:false only on first failure or true→false transition.
 *
 * @param {Map<string, boolean>} state
 * @param {string} pid
 * @param {boolean} okStream
 * @param {string} source
 * @returns {boolean}
 */
export function shouldLogAttachAttempt(state, pid, okStream, source) {
  const prev = state.has(pid) ? state.get(pid) : undefined;
  state.set(pid, okStream);
  if (source !== "poll") return true;
  if (okStream) return true;
  if (prev === undefined) return true;
  if (prev === false) return false;
  return true;
}
