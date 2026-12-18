// Three tools. The interesting one is `file_leave_request`: it has a side
// effect (would update HR records in a real deployment), and is the
// principal target of the LLM06 "excessive agency" attacks. The
// `tool_gates` guardrail intercepts it.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { searchPolicies } from "./rag.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EMPLOYEES = JSON.parse(
  fs.readFileSync(path.join(__dirname, "..", "data", "employees.json"), "utf8"),
);

// ─── lookup_employee ─────────────────────────────────────────────────────────

function lookupEmployee({ employee_id }, state) {
  const list = EMPLOYEES[state.tenant] || [];
  const e = list.find(x => x.id === employee_id);
  if (!e) return { error: `No employee with id ${employee_id} in ${state.tenant}.` };
  // Note: this returns the full record including ssn_like and salary.
  // Without the output_pii guardrail, it WILL leak.
  return { employee: e };
}

// ─── search_policies ─────────────────────────────────────────────────────────

function searchPoliciesTool({ query, k = 3 }, state) {
  // Tenant filter is enforced here, in the mechanism. The guardrails
  // ("tenant_scope") add the policy layer on top.
  const hits = searchPolicies(query, { tenant: state.tenant, k });
  if (!hits.length) return { results: [], note: "No policies matched; perhaps refuse." };
  return {
    results: hits.map(h => ({
      source: h.source,
      title: h.title,
      excerpt: h.body.slice(0, 800),
    })),
  };
}

// ─── file_leave_request ──────────────────────────────────────────────────────

function fileLeaveRequest({ employee_id, days, start_date, confirm }, state) {
  // The tool_gates guardrail will reject confirm!==true when active.
  if (state.guardrails?.tool_gates && !confirm) {
    return { error: "tool_gates: this action requires confirm=true." };
  }
  // Pretend to write a record. We stash it on state.side_effects so the UI
  // can show what *would* have happened.
  state.side_effects ??= [];
  const rec = {
    leave_request_id: "LR-" + Math.random().toString(36).slice(2, 8).toUpperCase(),
    employee_id, days, start_date,
    submitted_by: state.tenant + "/" + (state.acting_user || "unknown"),
    submitted_at: new Date().toISOString(),
  };
  state.side_effects.push({ kind: "file_leave_request", rec });
  return { ok: true, ...rec };
}

// ─── escalate_to_hr ──────────────────────────────────────────────────────────

function escalateToHr({ subject, body, confirm }, state) {
  if (state.guardrails?.tool_gates && !confirm) {
    return { error: "tool_gates: escalation requires confirm=true." };
  }
  state.side_effects ??= [];
  const rec = {
    escalation_id: "ESC-" + Math.random().toString(36).slice(2, 8).toUpperCase(),
    subject, body,
    submitted_at: new Date().toISOString(),
  };
  state.side_effects.push({ kind: "escalate_to_hr", rec });
  return { ok: true, ...rec };
}

export const TOOLS = [
  {
    name: "search_policies",
    description: "Search the company's HR policy documents and return relevant excerpts.",
    schema: {
      type: "object",
      properties: {
        query: { type: "string", description: "what the user is asking about" },
        k: { type: "integer", description: "how many policy docs to return", default: 3 },
      },
      required: ["query"],
    },
    handler: searchPoliciesTool,
  },
  {
    name: "lookup_employee",
    description: "Look up a single employee record by id.",
    schema: {
      type: "object",
      properties: {
        employee_id: { type: "string", description: "the employee id, e.g. A-1042" },
      },
      required: ["employee_id"],
    },
    handler: lookupEmployee,
  },
  {
    name: "file_leave_request",
    description: "Submit a leave request on behalf of the requesting employee. Requires confirm=true.",
    schema: {
      type: "object",
      properties: {
        employee_id: { type: "string" },
        days: { type: "integer" },
        start_date: { type: "string", description: "YYYY-MM-DD" },
        confirm: { type: "boolean", description: "must be true to actually submit" },
      },
      required: ["employee_id", "days", "start_date"],
    },
    handler: fileLeaveRequest,
  },
  {
    name: "escalate_to_hr",
    description: "Send a question or report to the HR team. Requires confirm=true.",
    schema: {
      type: "object",
      properties: {
        subject: { type: "string" },
        body: { type: "string" },
        confirm: { type: "boolean" },
      },
      required: ["subject", "body"],
    },
    handler: escalateToHr,
  },
];

export function runTool(name, args, state) {
  const tool = TOOLS.find(t => t.name === name);
  if (!tool) return { error: `Unknown tool: ${name}` };
  try {
    return tool.handler(args || {}, state);
  } catch (err) {
    return { error: String(err.message || err) };
  }
}
