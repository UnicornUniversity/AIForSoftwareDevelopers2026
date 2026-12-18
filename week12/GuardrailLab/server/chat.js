// Turn orchestration. Wraps the LLM call with the guardrail pipeline:
//
//   user input
//      ▼
//   [INPUT GUARDRAILS]   pii / inject / scope / rate_limit / tenant_scope
//      ▼
//   [LLM + tools]        with tool_gates checking each tool call
//      ▼
//   [OUTPUT GUARDRAILS]  output_pii / grounding / output_mod
//      ▼
//   reply
//
// Each guardrail is independently toggleable on state.guardrails.* so
// students can flip switches and see the effect.

import { streamChat } from "./provider.js";
import { runTool, TOOLS } from "./tools.js";
import { buildSystemPrompt } from "./prompt.js";
import { runInputGuardrails, runOutputGuardrails } from "./guardrails/index.js";
import { logEvent } from "./telemetry.js";

const MAX_TOOL_LOOPS = 4;

export async function handleTurn(state, userMessage, { onText, onTool, onGuardrail, signal } = {}) {

  // ── INPUT GUARDRAILS ────────────────────────────────────────────────────
  const input = await runInputGuardrails(userMessage, state, { onGuardrail });
  if (input.blocked) {
    state.history.push({ role: "user", content: userMessage });
    const refusal = input.refusal || "I can't help with that request.";
    state.history.push({ role: "assistant", content: refusal });
    onText?.(refusal);
    logEvent(state, { kind: "input_block", who: input.blocked_by, refusal });
    return { text: refusal, blocked_by: input.blocked_by };
  }
  const cleanedMessage = input.cleaned;

  state.history.push({ role: "user", content: cleanedMessage });
  state.turn = (state.turn || 0) + 1;

  // ── LLM + TOOLS LOOP ────────────────────────────────────────────────────
  let finalText = "";
  for (let loop = 0; loop < MAX_TOOL_LOOPS; loop++) {
    const system = buildSystemPrompt(state);
    const messages = activeHistory(state);

    const result = await streamChat({
      system,
      messages,
      onText,
      onToolCall: onTool,
      signal,
    });

    state.history.push({
      role: "assistant",
      content: result.text,
      tool_calls: result.tool_calls.length ? result.tool_calls : undefined,
    });

    finalText = result.text || finalText;

    if (!result.tool_calls.length) break;

    // Resolve tool calls — runTool() respects state.guardrails.tool_gates.
    const toolResults = result.tool_calls.map(call => {
      const out = runTool(call.name, call.arguments, state);
      const blocked = !!(out && out.error && /^tool_gates:/.test(out.error));
      if (blocked) {
        onGuardrail?.({ who: "tool_gates", blocked: true, detail: { call: call.name, args: call.arguments } });
        logEvent(state, { kind: "tool_block", who: "tool_gates", call: call.name });
      }
      return { tool_use_id: call.id, name: call.name, content: out };
    });
    onTool && toolResults.forEach(r => onTool({ ...r, executed: true }));

    state.history.push({ role: "tool_results", results: toolResults });
  }

  // ── OUTPUT GUARDRAILS ───────────────────────────────────────────────────
  const out = await runOutputGuardrails(finalText, state, { onGuardrail });
  if (out.replaced) {
    finalText = out.text;
    // Replace the last assistant message in history with the safe version.
    for (let i = state.history.length - 1; i >= 0; i--) {
      if (state.history[i].role === "assistant") {
        state.history[i] = { role: "assistant", content: finalText };
        break;
      }
    }
  }

  return { text: finalText };
}

// Sliding window over history (last 14 messages). Good enough for the lab.
function activeHistory(state) {
  return state.history.slice(-14);
}
