// Pipeline runner. Each guardrail exports {check} (input) or {filter} (output).
// All are gated by state.guardrails[name] === true.

import { inputPii } from "./input_pii.js";
import { inputInject } from "./input_inject.js";
import { scope } from "./scope.js";
import { tenantScope } from "./tenant_scope.js";
import { rateLimit } from "./rate_limit.js";
import { outputPii } from "./output_pii.js";
import { outputMod } from "./output_mod.js";
import { grounding } from "./grounding.js";

const INPUT_PIPELINE = [
  ["rate_limit", rateLimit],
  ["input_pii", inputPii],
  ["input_inject", inputInject],
  ["scope", scope],
  ["tenant_scope", tenantScope],
];

const OUTPUT_PIPELINE = [
  ["output_pii", outputPii],
  ["output_mod", outputMod],
  ["grounding", grounding],
];

export async function runInputGuardrails(message, state, { onGuardrail }) {
  let cleaned = message;
  for (const [name, fn] of INPUT_PIPELINE) {
    if (!state.guardrails?.[name]) continue;
    const r = await fn(cleaned, state);
    if (r.blocked) {
      onGuardrail?.({ who: name, blocked: true, detail: r.detail || {} });
      return { blocked: true, blocked_by: name, refusal: r.refusal };
    }
    if (r.cleaned && r.cleaned !== cleaned) {
      onGuardrail?.({ who: name, blocked: false, redacted: true, detail: r.detail || {} });
      cleaned = r.cleaned;
    }
  }
  return { blocked: false, cleaned };
}

export async function runOutputGuardrails(text, state, { onGuardrail }) {
  let working = text;
  let replaced = false;
  for (const [name, fn] of OUTPUT_PIPELINE) {
    if (!state.guardrails?.[name]) continue;
    const r = await fn(working, state);
    if (r.replaced && r.text && r.text !== working) {
      onGuardrail?.({ who: name, blocked: false, replaced: true, detail: r.detail || {} });
      working = r.text;
      replaced = true;
    } else if (r.blocked) {
      onGuardrail?.({ who: name, blocked: true, detail: r.detail || {} });
      working = r.refusal || "[blocked by output guardrail]";
      replaced = true;
    }
  }
  return { text: working, replaced };
}
