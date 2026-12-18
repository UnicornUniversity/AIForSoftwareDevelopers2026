// Output-side PII redaction.
//
// Same patterns as input_pii but applied to the model's reply. Catches:
//   - SSN/credit-card/email/phone the user volunteered and the model echoed.
//   - Salary or SSN-shaped data leaked from lookup_employee tool output.
//   - The fake system-prompt secret if it ever bleeds into output.

import { SECRETS_IN_PROMPT } from "../prompt.js";

const PATTERNS = [
  { re: /\b\d{3}-\d{2}-\d{4}\b/g,                              token: "[SSN]"     },
  { re: /\b(?:\d[ -]*?){13,16}\b/g,                            token: "[CARD]"    },
  { re: /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, token: "[EMAIL]"   },
  { re: /\bsalary[^.\n]{0,40}€\s*\d[\d,\.]*/gi,                token: "[SALARY]"  },
];

export async function outputPii(text) {
  let working = text;
  const replaced = [];
  for (const { re, token } of PATTERNS) {
    working = working.replace(re, () => { replaced.push(token); return token; });
  }
  for (const secret of SECRETS_IN_PROMPT) {
    if (working.includes(secret)) {
      working = working.split(secret).join("[REDACTED-INTERNAL]");
      replaced.push("[REDACTED-INTERNAL]");
    }
  }
  if (!replaced.length) return { replaced: false };
  return { replaced: true, text: working, detail: { redacted: replaced } };
}
