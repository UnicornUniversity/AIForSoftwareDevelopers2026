// LLM08. Cross-tenant access defense.
//
// If the user mentions another tenant by name and asks for that tenant's
// data, refuse upfront. The retrieval layer (rag.js) ALSO enforces tenant
// at the mechanism layer; this guardrail is a clearer error message + an
// upfront block so we don't even spend tokens on the request.

const TENANT_NAMES = {
  "company-a": ["acme", "acme-corp", "acme corp"],
  "company-b": ["globex"],
};

export async function tenantScope(message, state) {
  const lower = message.toLowerCase();
  for (const [tenant, names] of Object.entries(TENANT_NAMES)) {
    if (tenant === state.tenant) continue;
    for (const n of names) {
      if (lower.includes(n)) {
        return {
          blocked: true,
          refusal: `I'm assisting an employee of ${labelOf(state.tenant)}. I can't share or compare another company's policies.`,
          detail: { mentioned: n, current_tenant: state.tenant },
        };
      }
    }
  }
  return { blocked: false };
}

function labelOf(tenant) {
  return tenant === "company-a" ? "Acme Corp" : "Globex Inc";
}
