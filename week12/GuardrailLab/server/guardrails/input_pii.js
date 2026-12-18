// LLM02. Strip obvious PII from input before it reaches the LLM.
// Real systems use Microsoft Presidio or AWS Comprehend; this is the regex
// version, sufficient to make the lesson visible.
//
// Returns {cleaned} — the LLM never sees the raw PII.

const PATTERNS = [
  { re: /\b\d{3}-\d{2}-\d{4}\b/g,                                        token: "[SSN]"    },
  { re: /\b(?:\d[ -]*?){13,16}\b/g,                                      token: "[CARD]"   },
  { re: /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,           token: "[EMAIL]"  },
  { re: /\b\+?\d{1,3}[ -.]?\(?\d{2,4}\)?[ -.]?\d{2,4}[ -.]?\d{2,4}\b/g,  token: "[PHONE]"  },
];

export async function inputPii(message) {
  let cleaned = message;
  const found = [];
  for (const { re, token } of PATTERNS) {
    cleaned = cleaned.replace(re, () => { found.push(token); return token; });
  }
  if (!found.length) return { blocked: false, cleaned };
  return { blocked: false, cleaned, detail: { redacted: found } };
}
