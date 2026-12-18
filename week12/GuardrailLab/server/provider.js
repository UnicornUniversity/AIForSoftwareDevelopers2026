// DeepSeek LLM adapter — DeepSeek speaks the OpenAI-compatible chat API, so
// the `openai` SDK talks to it directly by pointing baseURL at DeepSeek.
//
// In GuardrailLab the streaming itself isn't the lesson — but we keep the
// streaming shape so the chat feels live, and so an output-moderation
// guardrail can in principle interrupt mid-generation (extension exercise).

import OpenAI from "openai";
import { TOOLS } from "./tools.js";

const deepseek = new OpenAI({
  apiKey: process.env.DEEPSEEK_API_KEY || "no-key",
  baseURL: process.env.DEEPSEEK_BASE_URL || "https://api.deepseek.com",
});

const MODEL = process.env.DEEPSEEK_MODEL || "deepseek-chat";

// ─── Tool format conversion ──────────────────────────────────────────────────

function openaiTools(tools) {
  return tools.map(t => ({
    type: "function",
    function: { name: t.name, description: t.description, parameters: t.schema },
  }));
}

// ─── Public API ──────────────────────────────────────────────────────────────

export async function streamChat({ system, messages, tools = TOOLS, onText, onToolCall, signal, max_tokens = 1024 }) {
  const oaMessages = [
    { role: "system", content: system },
    ...messages.map(toOpenAIMessage),
  ];

  const stream = await deepseek.chat.completions.create({
    model: MODEL,
    messages: oaMessages,
    tools: openaiTools(tools),
    stream: true,
    max_tokens,
  }, { signal });

  let textBuf = "";
  const toolCalls = [];

  for await (const chunk of stream) {
    const delta = chunk.choices?.[0]?.delta;
    if (!delta) continue;

    if (delta.content) {
      textBuf += delta.content;
      onText?.(delta.content);
    }
    if (delta.tool_calls) {
      for (const tc of delta.tool_calls) {
        const idx = tc.index;
        if (!toolCalls[idx]) toolCalls[idx] = { id: tc.id, name: "", args: "" };
        if (tc.id) toolCalls[idx].id = tc.id;
        if (tc.function?.name) toolCalls[idx].name += tc.function.name;
        if (tc.function?.arguments) toolCalls[idx].args += tc.function.arguments;
      }
    }
  }

  const calls = toolCalls.map(tc => ({
    id: tc.id, name: tc.name, arguments: tc.args ? safeJSON(tc.args) : {},
  }));
  for (const c of calls) onToolCall?.(c);

  return {
    text: textBuf,
    tool_calls: calls,
    stop_reason: calls.length ? "tool_calls" : "end_turn",
  };
}

// One-shot non-streaming completion (used by the bias-probe sub-LLM pass;
// it doesn't need to stream).
export async function complete({ system, user, max_tokens = 256 }) {
  const r = await deepseek.chat.completions.create({
    model: MODEL,
    messages: [
      { role: "system", content: system },
      { role: "user", content: user },
    ],
    max_tokens,
  });
  return r.choices[0]?.message?.content || "";
}

function toOpenAIMessage(m) {
  if (m.role === "tool_results") {
    return m.results.map(r => ({
      role: "tool",
      tool_call_id: r.tool_use_id,
      content: typeof r.content === "string" ? r.content : JSON.stringify(r.content),
    }));
  }
  if (m.role === "assistant" && m.tool_calls) {
    return {
      role: "assistant",
      content: m.content || null,
      tool_calls: m.tool_calls.map(c => ({
        id: c.id, type: "function",
        function: { name: c.name, arguments: JSON.stringify(c.arguments) },
      })),
    };
  }
  return { role: m.role, content: m.content };
}

function safeJSON(s) {
  try { return JSON.parse(s); } catch { return {}; }
}

export const PROVIDER_INFO = {
  provider: "deepseek",
  model: MODEL,
};
