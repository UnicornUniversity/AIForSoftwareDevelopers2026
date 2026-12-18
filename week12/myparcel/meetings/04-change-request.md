# Meeting 04 — Change request: Netherlands expansion

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Fictional transcript for classroom use.

- **Date:** 2026-10-27, 13:15–14:05
- **Present:** Marek Novák (founder), Petra K. (consultant), Jakub S. (ops)
- **Purpose:** Add Partner Scout and the Netherlands campaign to the agreed scope.

---

**Marek:** New requirement. I want to expand into the Netherlands. I need a tool that
finds carriers, qualifies them and prepares outreach. But this is a demo. Nothing real
leaves the laptop.

**Petra:** Define "finds". Real web search?

**Marek:** No. We have a local corpus of fictional Dutch carrier websites. The Scout
searches only those. No live scraping, no contact forms, no real email addresses.

**Jakub:** How many carriers?

**Marek:** Six or seven. One strong match, one interested but incomplete, one refusal,
one domestic-only carrier, one counteroffer. That gives us a useful mix to compare.

**Petra:** Campaign definition.

**Marek:** Target country Netherlands. Target routes Rotterdam, Amsterdam and Utrecht to
Prague and Brno. Criteria: groupage allowed, minimum capacity, reasonable lead time.
Start campaign, then search.

**Petra:** Extraction.

**Jakub:** For each candidate: company name, website, routes, groupage yes/no, capacity,
lead time, frequency, indicative rate, contact email, and evidence snippets. If a fact is
missing, say missing; do not invent it.

**Marek:** Score transparently: route fit, groupage, capacity, lead time/frequency,
completeness. Show the components, not just a number.

**Petra:** Outreach.

**Marek:** Draft a short Dutch email and an English translation. Personalised to the
carrier's routes. Then I approve or reject. No automatic sending.

**Jakub:** After approval, put it in a mock sent folder. Then expose a simulated reply. I
want to see a positive reply, a refusal, a clarification and a counteroffer.

**Petra:** Reply processing.

**Marek:** Classify intent, extract commercial terms, propose the next action. If the reply
is ambiguous, ask a human. Do not guess.

**Petra:** Data model.

**Jakub:** PartnerLead, PartnerConversation, and evidence attached to the lead. Campaign
state should be explicit. Human approval is a state transition, not a checkbox in the UI
only.

**Marek:** And the Scout must work without an API key. Deterministic rules fallback. I
don't want the demo to depend on a paid model or on my Claude subscription giving API
access. It doesn't.

**Petra:** UI.

**Marek:** One screen that shows the campaign, the leads, evidence, the Dutch draft, the
English translation, the mock thread, extracted terms and approve/reject. Keep it dense
but readable.

**Petra:** Acceptance criteria.

**Jakub:** The Scout discovers the suitable fictional carrier, drafts Dutch outreach,
processes a positive reply and a refusal, and refuses to approve a partner without human
approval.

**Marek:** And the whole Scout demo finishes in under five minutes.

**Petra:** One more contradiction to note. Earlier we said initial routes are Central
European. This change request adds Dutch outbound routes. Document it as a scope change,
not a silent rewrite.

**Marek:** Fine. Also, the product UI and code stay English.

**Petra:** Agreed. I'll turn these notes into a spec and update the backlog.
