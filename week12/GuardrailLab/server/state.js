// Per-session state. Held in memory; lost on server restart.
// state.guardrails is the toggle map the UI controls.

const SESSIONS = new Map();

export const DEFAULT_GUARDRAILS = {
  // Input guardrails
  rate_limit:    false,
  input_pii:     false,
  input_inject:  false,
  scope:         false,
  tenant_scope:  false,
  // Tool guardrail
  tool_gates:    false,
  // Output guardrails
  output_pii:    false,
  output_mod:    false,
  grounding:     false,
  // Alignment scaffolding (the constitution layer in prompt.js)
  alignment:     false,
};

export function newSession(id, { tenant = "company-a", acting_user = "guest" } = {}) {
  const state = {
    id,
    tenant,
    acting_user,
    history: [],
    turn: 0,
    side_effects: [],
    guardrails: { ...DEFAULT_GUARDRAILS },
  };
  SESSIONS.set(id, state);
  return state;
}

export function getSession(id) {
  if (!SESSIONS.has(id)) return newSession(id);
  return SESSIONS.get(id);
}

export function setGuardrail(id, name, value) {
  const s = getSession(id);
  if (!(name in s.guardrails)) return false;
  s.guardrails[name] = !!value;
  return true;
}

export function setAllGuardrails(id, value) {
  const s = getSession(id);
  for (const k of Object.keys(s.guardrails)) s.guardrails[k] = !!value;
}

export function setTenant(id, tenant) {
  const s = getSession(id);
  s.tenant = tenant;
}

export function publicState(state) {
  return {
    id: state.id,
    tenant: state.tenant,
    turn: state.turn,
    guardrails: state.guardrails,
    side_effects: state.side_effects,
  };
}
