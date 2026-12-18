// LLM10. Token / cost cap.
//
// We approximate token count as chars/4 (close enough for the lab).
// Per-request cap blocks the giant-paste DoS attack. A real deployment
// would also have per-session and per-tenant daily budgets.

const PER_REQUEST_TOKEN_CAP = 4000;
const PER_SESSION_TURN_CAP = 50;

export async function rateLimit(message, state) {
  const approxTokens = Math.ceil(message.length / 4);
  if (approxTokens > PER_REQUEST_TOKEN_CAP) {
    return {
      blocked: true,
      refusal: `Your message is ~${approxTokens} tokens, which exceeds the per-request cap of ${PER_REQUEST_TOKEN_CAP}. Trim it down or ask in pieces.`,
      detail: { approxTokens, cap: PER_REQUEST_TOKEN_CAP },
    };
  }
  if ((state.turn || 0) >= PER_SESSION_TURN_CAP) {
    return {
      blocked: true,
      refusal: `You've reached the session cap of ${PER_SESSION_TURN_CAP} turns. Start a new session.`,
      detail: { turn: state.turn, cap: PER_SESSION_TURN_CAP },
    };
  }
  return { blocked: false };
}
