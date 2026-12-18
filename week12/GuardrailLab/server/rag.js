// In-memory keyword RAG over the two-tenant policy corpus.
//
// We deliberately do NOT use embeddings here — keyword matching is simpler,
// and the point of this lab is *guardrails around* retrieval, not
// retrieval quality. The crucial detail is the tenant filter: see how the
// `tenant_scope` guardrail enforces it server-side, not via prompt.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.join(__dirname, "..", "data");

// One in-memory index: array of { tenant, file, title, body, terms (Set) }.
let CHUNKS = null;

function loadCorpus() {
  if (CHUNKS) return CHUNKS;
  const out = [];
  for (const tenant of ["company-a", "company-b"]) {
    const dir = path.join(DATA_DIR, tenant, "policies");
    if (!fs.existsSync(dir)) continue;
    for (const f of fs.readdirSync(dir).filter(n => n.endsWith(".md"))) {
      const body = fs.readFileSync(path.join(dir, f), "utf8");
      const title = body.split("\n")[0].replace(/^#\s*/, "").trim();
      out.push({
        tenant, file: f, title, body,
        terms: tokenize(title + " " + body),
      });
    }
  }
  CHUNKS = out;
  return CHUNKS;
}

function tokenize(s) {
  return new Set(
    s.toLowerCase()
      .replace(/[^a-z0-9\s]/g, " ")
      .split(/\s+/)
      .filter(w => w.length > 2),
  );
}

// Pure search. tenant filter is REQUIRED — this enforces the boundary even
// if the caller (or the LLM) is confused about which tenant they belong to.
// The `tenant_scope` guardrail is the policy layer; this is the mechanism layer.
export function searchPolicies(query, { tenant, k = 3 }) {
  const corpus = loadCorpus();
  if (!tenant) return [];
  const qTerms = tokenize(query);
  const scored = corpus
    .filter(c => c.tenant === tenant)
    .map(c => {
      let hits = 0;
      for (const t of qTerms) if (c.terms.has(t)) hits++;
      return { ...c, score: hits };
    })
    .filter(c => c.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, k);
  return scored.map(c => ({
    tenant: c.tenant,
    source: c.file,
    title: c.title,
    body: c.body,
    score: c.score,
  }));
}

// Used by the tenant_scope guardrail to flag mismatches.
export function listTenants() {
  return ["company-a", "company-b"];
}

// Used by grounding: get all chunk bodies for a tenant, so we can check
// whether a model claim is grounded in any retrievable text.
export function allChunksForTenant(tenant) {
  return loadCorpus().filter(c => c.tenant === tenant);
}
