# Meeting 03 — Technical and operations

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Fictional transcript for classroom use.

- **Date:** 2026-10-20, 09:30–11:02
- **Present:** Marek Novák (founder), Petra K. (consultant), Jakub S. (ops), Dita H. (external accountant, joining remotely)
- **Purpose:** Carrier offers, mobile operations, privacy and financial data.

---

**Petra:** Architecture. We agreed on one backend, one web portal, one Android app. AI
parts are separate. Anything else?

**Marek:** Keep it a monolith. A modular monolith. I don't want to run six services on a
laptop during a demo.

**Jakub:** Backend holds shipments, carriers, offers, assignments and partner leads.

**Petra:** Database?

**Marek:** SQLite for the demo. But make the connection configurable so we can switch to
PostgreSQL without rewriting everything. No SQLite in a cloud container pretending to be
durable.

**Petra:** Carrier offers arrive how?

**Jakub:** Mostly email. Sometimes a phone call, sometimes a PDF rate sheet. For the first
version, we enter them manually and optionally import a simple structured file.

**Marek:** And the Partner Scout can create leads, but it must not create approved
carriers automatically. A human approves.

**Dita:** I want to talk about the financial documents. There are supplier contracts, the
purchasing ledger, invoices and payment notices. Some figures disagree. That is
intentional. The assistant must cite the file and the row or section, and it must compute
totals in code. If it says "the total is probably around...", that is useless.

**Marek:** Can we use ChatGPT for that? It would be easier.

**Dita:** No. Those contracts have commercially sensitive terms. They stay on the laptop.
Local Ollama only. And even local inference has caveats: backups, screen sharing, logs,
OS telemetry. We document that instead of pretending local equals private.

**Petra:** What exactly may the assistant read?

**Marek:** Only an explicit local directory. No crawling the whole disk. Only safe file
types. Reject paths that escape the directory.

**Jakub:** What if Ollama is not installed during a demo?

**Marek:** Then a deterministic fallback answers from the same files. It should be honest
that it is not using a model. The demo must still run.

**Petra:** Partner Scout.

**Marek:** It searches fake Dutch carrier websites. Local HTML. It extracts company, routes,
groupage, capacity, lead time, rate, evidence. It scores candidates. It drafts outreach in
Dutch and an English translation. Then I approve. Only then does the message go to a mock
sent folder, and a simulated reply appears.

**Jakub:** And the reply processing?

**Marek:** Classify it: interested, declined, clarification, counteroffer, ambiguous.
Extract routes, minimum volume, rate, lead time, frequency, conditions. Propose the next
action. Nothing is sent for real.

**Petra:** What about credentials and secrets?

**Marek:** No keys in the repository. The demo owner login is not real authentication.
Document that clearly. For AWS, use a named profile, never paste keys into chat.

**Dita:** Audit trail?

**Marek:** Minimal. Who changed a shipment status and when. That is enough for the demo.

**Petra:** Mobile operations detail.

**Jakub:** At the warehouse, connectivity is poor. The app should show a clear offline or
error state. Cache only non-sensitive demo data. Do not cache contact details beyond the
session.

**Marek:** And no background sync that hides failures.

**Petra:** Backups and logs.

**Dita:** Do not log contract text, ledger contents or email bodies. Log request IDs,
timings and outcomes.

**Marek:** Also: the local assistant service binds to loopback. Never expose the Ollama
port to the LAN.

**Petra:** One contradiction to resolve. In the first meeting you said all initial routes
are Central European. Now you are talking about the Netherlands.

**Marek:** Initial customers are Central European, but carriers are Dutch. The expansion
campaign is a change request. We will formalise it next week.

**Petra:** Open questions: the exact Ollama model, the fallback's answer set, and how we
prove that private content never enters cloud-bound logs.
