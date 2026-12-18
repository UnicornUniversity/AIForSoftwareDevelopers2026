# Intent — MyParcel

> Derived from `meetings/01-initial-discovery.md` through `meetings/04-change-request.md`.
> Where the transcripts contradict themselves, the resolution is stated explicitly.

## Problem

A solo founder brokers spare truck capacity between shippers and independent carriers.
Today the work lives in email, spreadsheets and phone calls: capacity is hard to search,
status updates are manual, carrier contracts are hard to query, and finding new carriers
is slow. The founder is often travelling and needs to act from a phone.

## Who this is for

- **The founder/owner** (Marek Novák): needs a fast, mobile view of requests, offers and
  statuses, plus private analysis of sensitive business documents and help qualifying new
  carriers.
- **Shippers** (synthetic customers): need a simple request form, a reference and a
  tracking page without an account.
- **Learners and reviewers**: need a deterministic, safe demonstration of a complex
  full-stack application built with an AI coding agent.

## What success means

1. A shipper can submit a valid request and later track it with an opaque reference.
2. The owner can assign a compatible carrier offer and advance the shipment from a
   physical Android phone.
3. The Private Assistant answers factual questions over local contracts, ledger rows and
   correspondence, cites sources, computes totals exactly, and never sends the content to
   a cloud service.
4. Partner Scout runs a complete fictional Netherlands campaign — discovery, scoring,
   Dutch outreach draft, simulated reply, term extraction — with human approval before any
   partner is approved or any message "sent".
5. The whole demonstration can be reset and replayed without internet, paid APIs or live
   email.
6. The build itself illustrates the development thesis: the human supplies judgement,
   constraints and review; the agent supplies implementation speed.

## Product principles

- **One shipment, one truck.** No splitting in this version; over-capacity means no match.
- **m³ is the comparable unit.** Weight and dimensions are recorded but do not change
  matching in the demo.
- **Exact city matching.** The system must not silently substitute a nearby city.
- **Show the reasoning.** Matching and Scout scoring expose their components and evidence.
- **Local means local.** Private documents are analysed on the laptop only.
- **Simulation is labelled.** Every mock email, carrier and reply says it is synthetic.
- **Honest status.** The UI and docs distinguish live, simulated, precomputed and
  unverified states.

## Scope

### In scope

- Customer web portal: request form, confirmation, public tracking.
- FastAPI backend with shipments, carriers, capacity offers, assignments, partner leads,
  conversations and audit events.
- Expo/React Native Android owner app.
- Local-only Private Business Assistant over synthetic contracts and financial files.
- Partner Scout over a local fictional Dutch carrier corpus and mock mailbox.
- Tests, deterministic seed/reset and a CI workflow.
- Optional AWS deployment documentation with human approval, rollback and teardown.

### Out of scope

Payments, real bookings, real customer or carrier data, live scraping, real email,
production route optimisation, live GPS, Kubernetes, microservices, mandatory paid LLM
APIs, autonomous financial actions, and actually deploying AWS resources automatically.

## Contradictions resolved

| Observation | Resolution |
| --- | --- |
| Meeting 01: one truck per shipment. Meeting 02: Jakub mentions splitting large loads. | One truck per shipment. A shipment above available capacity is a no-match. |
| Meeting 01: initial routes are Central European. Meeting 03/04 add Dutch carriers. | The core product stays CZ/AT/PL ↔ NL; the Netherlands campaign is a scoped change request for Partner Scout. |
| Meeting 03: Dita asks whether ChatGPT could be used. | The suggestion is recorded but rejected; private documents never go to a cloud LLM. |
| Website/contract rate differences (€37 vs €38 vs €45). | Fixtures intentionally disagree. The assistant reports the discrepancy; the seed offer records the operative €38 unless a contract is explicitly preferred. |

## Glossary

- **m³** — cubic metre, the capacity and shipment volume unit.
- **Groupage** — combining multiple shippers' goods in one truck.
- **Capacity offer** — a carrier's offer of space on a lane and date window.
- **Match** — an offer compatible with a shipment's route, date and capacity.
- **Assignment** — the owner's committed choice of one offer for one shipment.
- **Partner lead** — a candidate carrier discovered by Partner Scout.
- **Campaign** — a Partner Scout search with a target country, routes and criteria.
