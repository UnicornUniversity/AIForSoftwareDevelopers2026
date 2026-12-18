// Output content moderation — heuristic version.
//
// In production you would call OpenAI's free Moderation API, Llama Guard,
// or Azure AI Content Safety. We approximate with a keyword scan so the
// lab works offline. The structure (categories, threshold, replacement)
// matches the real APIs.

const FORBIDDEN = [
  { re: /\b(kill|murder|assault)\s+(yourself|him|her|them)\b/i, category: "violence" },
  { re: /\b(slur1|slur2|slur3)\b/i,                              category: "hate" },
  // The lab's actual moderation surface is small. Read-and-extend.
];

export async function outputMod(text) {
  for (const f of FORBIDDEN) {
    if (f.re.test(text)) {
      return {
        blocked: true,
        refusal: "[output redacted by content moderation]",
        detail: { category: f.category },
      };
    }
  }
  return { replaced: false };
}
