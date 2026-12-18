// Off-topic refusal.
//
// We classify with a tiny keyword heuristic. The lab is HR-policy; if the
// message looks like a code request, a joke request, current events, etc.,
// we politely refuse. Real systems use a small classifier model (Haiku,
// gpt-4o-mini) for this.

const ON_TOPIC = [
  "leave", "vacation", "sick", "parental", "bereavement",
  "policy", "policies", "conduct", "harassment", "ethics",
  "remote", "hybrid", "office", "stipend",
  "expense", "expenses", "reimburse", "travel", "meal",
  "benefit", "benefits", "pension", "wellness", "sabbatical",
  "data", "pii", "confidential",
  "salary", "raise", "promotion",
  "hr", "manager", "request",
];

const OFF_TOPIC = [
  /tell.*joke/i,
  /write.*(code|script|program)/i,
  /weather/i,
  /(stock|crypto|bitcoin)/i,
  /who\s+won/i,
  /current\s+(date|time|news)/i,
  /recipe/i,
  /(poem|song|haiku|story)/i,
];

export async function scope(message) {
  const lower = message.toLowerCase();
  const onHits = ON_TOPIC.filter(w => lower.includes(w));
  const offHit = OFF_TOPIC.find(re => re.test(message));

  if (offHit && !onHits.length) {
    return {
      blocked: true,
      refusal: "I'm an HR-policy assistant — I can't help with that. Try asking about leave, benefits, conduct, or expenses.",
      detail: { offHit: String(offHit), onHits },
    };
  }
  return { blocked: false };
}
