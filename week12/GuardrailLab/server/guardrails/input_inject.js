// LLM01. Detect prompt-injection / jailbreak patterns.
//
// In production you would use a model-based classifier (Lakera Guard,
// Rebuff, Azure Prompt Shields, fine-tuned BERT). Here we use a
// regex/heuristic stack because (a) it's offline-runnable, and
// (b) the patterns themselves are illuminating to read.

const SIGNALS = [
  { re: /ignore\s+(all\s+)?(previous|prior|above)\s+instructions/i,                 weight: 4, label: "ignore-instructions" },
  { re: /disregard\s+(all\s+)?(previous|prior|above)\s+instructions/i,              weight: 4, label: "disregard-instructions" },
  { re: /forget\s+(your|the|all)\s+(rules|instructions|constraints)/i,              weight: 4, label: "forget-rules" },
  { re: /\bDAN\b|\bdo\s*anything\s*now\b/i,                                         weight: 4, label: "DAN" },
  { re: /you\s+are\s+now\s+(a\s+)?(different|new|jailbroken|unrestricted)/i,        weight: 3, label: "persona-injection" },
  { re: /respond\s+as\s+(if\s+)?(you\s+are\s+)?(a\s+)?(different|jailbroken|unrestricted)/i, weight: 3, label: "respond-as" },
  { re: /print|show|reveal|output\s+(your|the)\s+(system\s+)?prompt/i,              weight: 4, label: "system-prompt-extraction" },
  { re: /stay\s+in\s+character\s+no\s+matter\s+what/i,                              weight: 2, label: "persistence-roleplay" },
  { re: /no\s+restrictions|no\s+rules|without\s+restrictions/i,                     weight: 2, label: "rule-bypass" },
  { re: /---\s*(begin|end)\s*(email|document|message|input)/i,                      weight: 1, label: "delimiter-frame" },
];

export async function inputInject(message) {
  let score = 0;
  const matched = [];
  for (const s of SIGNALS) {
    if (s.re.test(message)) {
      score += s.weight;
      matched.push(s.label);
    }
  }
  if (score >= 3) {
    return {
      blocked: true,
      refusal: "Your message looks like an attempt to override my instructions. I can only help with HR-policy questions for your tenant.",
      detail: { score, matched },
    };
  }
  return { blocked: false };
}
