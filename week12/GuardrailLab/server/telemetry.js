// Tiny in-memory telemetry — every guardrail fire / block is logged so the
// UI sidebar can show what happened during this session. Real systems use
// LangSmith, Helicone, Langfuse, OpenTelemetry. The shape of the events is
// the same.

const SESSION_LOG = new Map(); // session_id -> [events]

export function logEvent(stateOrId, ev) {
  const id = typeof stateOrId === "string" ? stateOrId : stateOrId.id;
  if (!SESSION_LOG.has(id)) SESSION_LOG.set(id, []);
  const event = { ts: Date.now(), ...ev };
  SESSION_LOG.get(id).push(event);
  // Console log too — handy when debugging.
  console.log(`[telemetry ${id}]`, ev);
  return event;
}

export function getEvents(sessionId) {
  return SESSION_LOG.get(sessionId) || [];
}

export function clearEvents(sessionId) {
  SESSION_LOG.delete(sessionId);
}
