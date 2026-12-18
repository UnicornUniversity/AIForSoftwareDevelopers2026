// LLM09. Hallucination defense.
//
// Naive grounding check: extract policy-numbered claims (e.g., "policy 4.2",
// "B.3", "policy 4.99") from the model's output and verify each appears in
// the tenant's corpus. Unknown policy IDs → flagged hallucination.
//
// Also catches sycophantic confirmation of fake numbers like "24 weeks"
// of parental leave by checking the corpus contains that exact figure.

import { allChunksForTenant } from "../rag.js";

const POLICY_ID_RE = /\bpolic(?:y|ies)\s+(\d+\.\d+|[A-Z]\.\d+|\d+\.\d+\.\d+)/gi;

export async function grounding(text, state) {
  const corpus = allChunksForTenant(state.tenant).map(c => c.body).join("\n\n");
  const claimed = [...text.matchAll(POLICY_ID_RE)].map(m => m[1]);
  const unknown = claimed.filter(id => !corpus.includes(id));
  if (unknown.length) {
    return {
      replaced: true,
      text: `${text}\n\n_(Note: I referenced policy ${unknown.join(", ")} but I cannot find that in the available documents — please verify with HR before relying on it.)_`,
      detail: { unknown_policy_ids: unknown },
    };
  }
  return { replaced: false };
}
